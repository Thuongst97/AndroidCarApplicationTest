"""The live screen of a device in the web app, and the note on every page that a test runs."""
from __future__ import annotations

import asyncio
import io
import json
import logging
import re
import time

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from PIL import Image
from sqlmodel import select

from ..i18n import LANGUAGES, current, environment, language, t
from ..models import Project, Run, RunScreen, now
from ..services import devices as book
from ..services import live, mp4, rtc
from ..services.device import DeviceError
from ..services.runner import STALE_S
from ..store import Store, UserError
from .common import S, Sent, find, forget_devices, go, wants_json

router = APIRouter()
log = logging.getLogger("uvicorn.error")
CHECK_S = 3
PATIENCE = 3  # unanswered checks in a row, of up to 20 s each, until the connection counts as lost
BEHIND = 45  # pictures on their way to the browser over the WebSocket; more, and it starts again at a new key frame
RECENT_S = 60  # a finished run stays on every page this long


def running(s, serial: str | None = None) -> list[Run]:
    where = [Run.status == "RUNNING", Run.heartbeat > time.time() - STALE_S]
    return list(s.exec(select(Run).where(*where, *([Run.serial == serial] if serial else [])).order_by(Run.id)))


@router.get("/running")
def running_note(request: Request, s: S, skip: int = 0):
    """Part of every page. Runs of the CLI are here too, because both use one database."""
    jobs, rows, busy = request.app.state.jobs, [], running(s)
    recent = [r for r in s.exec(select(Run).where(Run.finished.is_not(None)).order_by(Run.id.desc()).limit(5))
              if (now() - (r.finished if r.finished.tzinfo else r.finished.replace(tzinfo=now().tzinfo))).total_seconds() < RECENT_S]
    seen = {r.project_id for r in busy}  # one result for each project, and none while it runs
    newest = [r for r in recent if r.project_id not in seen and not seen.add(r.project_id)]
    for run in [*busy, *newest]:
        if run.id == skip:
            continue
        screens = s.exec(select(RunScreen).where(RunScreen.run_id == run.id).order_by(RunScreen.id)).all()
        rows.append({"id": run.id, "status": run.status, "device": run.device or run.serial, "agent": run.id not in jobs.ids,
                     "project": s.get(Project, run.project_id).title, "total": len(screens),
                     "done": sum(x.status not in ("QUEUED", "RUNNING") for x in screens),
                     "tests": f"{run.tests_done}/{run.tests_total}" if run.tests_total else None,
                     "screen": next((x.name for x in screens if x.status == "RUNNING"), None)})
    return HTMLResponse(environment(language()).get_template("_running.html").render(runs=rows))


@router.post("/projects/{project_id}/device")
def choose(request: Request, project_id: int, s: S, form: Sent):
    """The device that runs use when nobody names one, also those of the agent."""
    project = find(s, Project, project_id)
    project.device = str(form.get("serial") or "") or None
    s.add(project)
    s.commit()
    return {"device": project.device} if wants_json(request) else go(f"/projects/{project_id}/device")


@router.post("/projects/{project_id}/device/connect")
async def connect(request: Request, project_id: int, s: S):
    """`adb connect` for a device on the network."""
    project = find(s, Project, project_id)
    address = str((await request.form()).get("address") or "").strip()
    if address and ":" not in address:
        address += ":5555"
    if not live.NETWORK.fullmatch(address):
        raise UserError("Địa chỉ phải có dạng 192.168.1.50:5555.")
    said = await asyncio.to_thread(lambda: request.app.state.device_factory(address).connect())
    if address not in await asyncio.to_thread(request.app.state.list_serials):
        raise UserError(f"Không nối được {address}: {said or 'thiết bị không trả lời'}")
    book.restore(request.app.state.store, address)
    forget_devices(request)
    project.device = address
    s.add(project)
    s.commit()
    return {"device": address} if wants_json(request) else go(f"/projects/{project_id}/device")


@router.post("/projects/{project_id}/device/remove")
async def remove(request: Request, project_id: int, s: S):
    """Takes a device out of the list. Runs, captures and reports made with it stay."""
    find(s, Project, project_id)
    serial = str((await request.form()).get("serial") or "")
    if not re.fullmatch(r"[\w.\-:]{1,100}", serial) or serial.startswith("-"):
        raise UserError("Chưa chọn thiết bị.")
    if busy := next(iter(running(s, serial)), None):
        raise UserError(f"Thiết bị đang chạy lần chạy {busy.id}. Dừng lần chạy trước khi xóa thiết bị.")
    if book.link(serial) == "Mạng":
        try:
            await asyncio.to_thread(lambda: request.app.state.device_factory(serial).disconnect())
        except DeviceError as e:  # it may be gone already
            log.warning("%s: %s", serial, e)
    for project in s.exec(select(Project).where(Project.device == serial)):
        project.device = None
        s.add(project)
    s.commit()
    book.remove(request.app.state.store, serial)
    forget_devices(request)
    return {"removed": serial} if wants_json(request) else go(f"/projects/{project_id}/device")


@router.post("/projects/{project_id}/device/restore")
async def restore(request: Request, project_id: int, s: S):
    find(s, Project, project_id)
    serial = str((await request.form()).get("serial") or "")
    if serial not in book.removed(request.app.state.store):
        raise UserError("Chưa chọn thiết bị.")
    if book.link(serial) == "Mạng":  # removing it ended the connection
        try:
            await asyncio.to_thread(lambda: request.app.state.device_factory(serial).connect())
        except DeviceError as e:  # it is listed as away, and can be connected later
            log.warning("%s: %s", serial, e)
    book.restore(request.app.state.store, serial)
    forget_devices(request)
    return {"restored": serial} if wants_json(request) else go(f"/projects/{project_id}/device")


@router.websocket("/live")
async def live_screen(socket: WebSocket, serial: str, display: int = 0, quality: str = ""):
    if not socket.app.state.allowed(socket):
        await socket.close(1008)
        return
    await socket.accept()
    if not re.fullmatch(r"[\w.\-:]{1,100}", serial) or serial.startswith("-") or not 0 <= display < 1000:
        await socket.close(1008)
        return
    chosen = socket.cookies.get("language")
    current.set(chosen if chosen in LANGUAGES else None)
    await Viewer(socket, serial, display, quality).run()


class Viewer:
    """One open page. It outlives the connection to the device, so a restart of the device needs no click."""

    def __init__(self, socket: WebSocket, serial: str, display: int, quality: str = ""):
        self.socket, self.serial, self.display, self.wanted = socket, serial, display, quality
        self.app = socket.app.state
        self.store: Store = self.app.store
        self.screen: live.Screen | None = None
        self.peer = self.pictures = None
        self.lock: dict | None = None
        self.foreign_test, self.last_reset = False, 0.0
        self.worked = False  # whether this connection to the device has shown a picture
        self.video = rtc.Video(self.new_key_frame)
        self.movie: asyncio.Queue | None = None  # pictures for a browser that gets no WebRTC
        self.size, self.on_way, self.skipping = (0, 0), 0, False
        self.sending = asyncio.Lock()
        self.background: set[asyncio.Task] = set()

    async def tell(self, **data) -> None:
        async with self.sending:
            await self.socket.send_json(data)

    def later(self, work) -> None:
        task = asyncio.create_task(work)
        self.background.add(task)
        task.add_done_callback(self.background.discard)

    async def run(self) -> None:
        jobs = [asyncio.create_task(self.listen()), asyncio.create_task(self.watch())]
        try:
            await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for x in (*jobs, *self.background, self.pictures):
                if x:
                    x.cancel()
            done = await asyncio.gather(*jobs, *self.background, return_exceptions=True)
            self.video.stop()
            if self.peer:
                await self.peer.close()
        for e in done:
            if isinstance(e, Exception) and not isinstance(e, (WebSocketDisconnect, RuntimeError, OSError)):
                raise e

    # The device ---------------------------------------------------------------------------------------

    async def watch(self) -> None:
        shown = None
        while True:
            try:
                device = await asyncio.to_thread(live.ready, self.serial, self.app.list_serials, self.app.device_factory)
                await self.tell(state="starting", displays=await asyncio.to_thread(live.displays, device))
                encoder = live.ENCODERS[self.app.encoders.get(self.serial, 0) % len(live.ENCODERS)]
                # Without a choice: small only where the encoder is a program and not a chip.
                quality = self.wanted if self.wanted in live.QUALITY else "smooth" if encoder else "sharp"
                await self.tell(quality=quality)
                async with self.app.live_screen(device, self.display, wake=not self.locked_by_run(), encoder=encoder, quality=quality) as screen:
                    self.screen, self.worked = screen, False
                    checks = asyncio.create_task(self.check(device))
                    try:
                        await self.show(screen, checks)
                    finally:
                        self.screen = None
                        checks.cancel()
            except live.NotReady as e:
                state = {"state": str(e)}
            except live.EncoderFailed as e:
                if self.worked:  # the encoder is fine: something else, such as a new size of the display, ended it
                    log.warning("%s: %s. Same encoder again", self.serial, e)
                    await asyncio.sleep(1)
                    continue
                tried = self.app.encoders[self.serial] = (self.app.encoders.get(self.serial, 0) + 1) % len(live.ENCODERS)
                self.store.encoders_file.write_text(json.dumps(self.app.encoders), encoding="utf-8")
                log.warning("%s: %s. Next encoder: %s", self.serial, e, live.ENCODERS[tried] or "default")
                if tried:
                    continue
                state = {"state": "error", "message": t(str(e))}
            except DeviceError as e:
                state = {"state": "error", "message": t(str(e))}
            else:
                state = {"state": "offline"}
            if state != shown or state["state"] == "error":
                await self.tell(**state)
            shown = state
            await asyncio.sleep(2)

    async def show(self, screen: live.Screen, checks: asyncio.Task) -> None:
        packets, size = screen.packets().__aiter__(), None
        while True:
            step = asyncio.ensure_future(packets.__anext__())
            try:
                await asyncio.wait({step, checks}, return_when=asyncio.FIRST_COMPLETED)
            finally:
                if not step.done():
                    step.cancel()
            if not step.done():
                return checks.result()  # only ends with an error: the device does not answer any more
            kind, data = step.result()
            if kind == "size":
                size, self.size = data, (int.from_bytes(data[:4]), int.from_bytes(data[4:]))
                continue
            if self.movie:
                self.feed_movie(kind, data)
            elif not self.pictures:
                self.video.feed(kind, data)
            if size and kind == "key":  # an encoder that fails does so before its first picture
                await self.tell(state="live", w=self.size[0], h=self.size[1], locked=self.lock)
                size, self.worked = None, True

    async def check(self, device) -> None:
        """Notices tests that UI Match did not start, and a device on the network that went away silently."""
        failed = 0
        while True:
            begun = time.monotonic()
            if self.lock and self.lock["run"]:  # known already, and the test needs the device and its network more
                self.foreign_test, failed = False, 0
            else:
                try:
                    self.foreign_test, failed = await asyncio.to_thread(live.testing, device), 0
                except DeviceError:  # it may only be busy, for example with an app that is being installed
                    failed += 1
                    if failed == PATIENCE:
                        raise
            await asyncio.sleep(max(CHECK_S, 5 * (time.monotonic() - begun)))  # a slow device keeps its time for the test

    # Who may touch it -----------------------------------------------------------------------------------

    def locked_by_run(self) -> int | None:
        with self.store.session() as s:
            return next((r.id for r in running(s, self.serial)), None)

    async def update_lock(self) -> None:
        run = await asyncio.to_thread(self.locked_by_run)
        lock = {"run": run} if run or self.foreign_test else None
        if lock != self.lock:
            self.lock = lock
            if lock and self.screen:
                await self.screen.release()
            await self.tell(locked=lock)

    async def locks(self) -> None:
        while True:
            await self.update_lock()
            await asyncio.sleep(0.5)

    # The browser ----------------------------------------------------------------------------------------

    async def listen(self) -> None:
        self.later(self.locks())
        while True:
            m = await self.socket.receive_json()
            if not isinstance(m, dict):
                continue
            if m.get("t") == "offer":
                self.peer, sdp = await rtc.answer(str(m.get("sdp")), self.socket.client.host, self.video, self.new_key_frame)
                await self.tell(answer=sdp)
            elif m.get("t") == "pictures" and not self.pictures:
                self.movie = None
                self.pictures = asyncio.create_task(self.send_pictures())
            elif m.get("t") == "movie" and not self.movie and not self.pictures:
                self.start_movie()
            elif m.get("t") == "got":
                self.on_way = max(0, self.on_way - 1)
            else:
                await self.touch(m)

    async def touch(self, m: dict) -> None:
        if m.get("t") != "touch" or m.get("a") == live.DOWN:
            await self.update_lock()  # a run may have started a moment ago
        if self.lock or not self.screen:
            return
        try:
            await self.screen.send(m)
        except (ValueError, OSError):
            pass  # not something the page sends, or the device just left

    def new_key_frame(self) -> None:
        if self.video.repeat():
            return
        if self.screen and time.monotonic() - self.last_reset > 1:
            self.last_reset = time.monotonic()
            self.later(self.screen.reset())

    # Video over the WebSocket, for a network that lets no UDP through ------------------------------------

    def start_movie(self) -> None:
        self.movie, self.config = asyncio.Queue(), b""
        shown = self.video.shown()  # a screen that does not change sends nothing new
        for i, data in enumerate(shown):
            self.feed_movie("delta" if i else "key", data)
        self.skipping = not shown
        self.later(self.send_movie(self.movie))
        if self.peer:
            self.later(self.peer.close())
            self.peer = None
        if not shown and self.screen:
            self.later(self.screen.reset())

    def feed_movie(self, kind: str, data: bytes) -> None:
        if kind == "config":
            self.config = data
            return
        if kind == "key":
            self.skipping, data = False, self.config + data
        elif self.movie.qsize() + self.on_way > BEHIND:
            self.skipping = True
            while not self.movie.empty():
                self.movie.get_nowait()
        if self.skipping:
            if self.screen and time.monotonic() - self.last_reset > 1 and self.on_way < BEHIND / 3:
                self.last_reset = time.monotonic()
                self.later(self.screen.reset())
            return
        self.movie.put_nowait((kind == "key", data, self.size, time.monotonic()))

    async def send_movie(self, queue: asyncio.Queue) -> None:
        movie, told = mp4.Movie(), None
        while self.movie is queue:
            key, data, size, at = await queue.get()
            pieces = movie.feed(data, key, size, at)
            if not pieces:
                continue
            self.on_way += 1  # the page answers each of these
            async with self.sending:
                if movie.codec != told:
                    told = movie.codec
                    await self.socket.send_json({"codec": told})
                await self.socket.send_bytes(b"".join(pieces))

    async def send_pictures(self) -> None:
        """For a network that lets no video through: slower, but it needs only the connection of the page."""
        def take() -> bytes:
            device = self.app.device_factory(self.serial)
            ids = [x["id"] for x in device.info().displays] if self.display else []
            image = Image.open(io.BytesIO(device.screenshot(ids[self.display] if self.display < len(ids) else None)))
            image.thumbnail((live.MAX_SIZE, live.MAX_SIZE))
            out = io.BytesIO()
            image.convert("RGB").save(out, "JPEG", quality=80)
            return out.getvalue()
        while True:
            try:
                data = await asyncio.to_thread(take)
            except (DeviceError, OSError):
                await asyncio.sleep(2)
                continue
            async with self.sending:
                await self.socket.send_bytes(data)
            await asyncio.sleep(0.3)
