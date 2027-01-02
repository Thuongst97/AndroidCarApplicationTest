import asyncio
import concurrent.futures
import contextlib
import struct
import time
from types import SimpleNamespace

import pytest
from helpers import FakeDevice, make_repo

from ui_match.main import create_app
from ui_match.models import Run, now
from ui_match.services import live
from fastapi.testclient import TestClient

HOST = {"host": "127.0.0.1:8000"}
TOUCH = {"t": "touch", "a": 0, "id": 1, "x": 300, "y": 200, "w": 1920, "h": 720}


def test_messages_for_the_device():
    assert live.message(TOUCH) == struct.pack(">BBqiiHHHii", 2, 0, 1, 300, 200, 1920, 720, 0xFFFF, 0, 0)
    assert len(live.message({**TOUCH, "t": "scroll", "dx": 0, "dy": -1})) == 21
    assert live.message({"t": "key", "key": "home"}) == struct.pack(">BBiiiBBiii", 0, 0, 3, 0, 0, 0, 1, 3, 0, 0)
    assert live.message({"t": "text", "text": "độ"})[5:].decode() == "độ"
    for bad in ({}, {**TOUCH, "x": 1921}, {**TOUCH, "x": "1"}, {**TOUCH, "a": 3}, {"t": "key", "key": "power"}, {"t": "text", "text": ""}):
        with pytest.raises(ValueError):
            live.message(bad)


class Phone(FakeDevice):
    """A device whose adb answers. `state` is what it says about its start."""
    boot, tests, connected = "1", "", 0

    def shell(self, *args, timeout=60):
        return {"getprop": self.boot, "dumpsys": self.tests if args[1] == "activity" else 'mBaseDisplayInfo=DisplayInfo{"Built-in, displayId 0", real'}[args[0]]

    def connect(self):
        self.connected += 1
        return "connected"

    def disconnect(self):
        self.connected -= 1


class FakeScreen:
    """Plays one connection per entry of `script`: packets, then the way it ends."""
    script, used, qualities, sent, released, after_picture = [], [], [], [], 0, None

    def __init__(self, device, display, wake, encoder, quality):
        FakeScreen.used.append(encoder)
        FakeScreen.qualities.append(quality)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        pass

    async def packets(self):
        yield "size", struct.pack(">ii", 1920, 720)
        end = FakeScreen.script.pop(0) if FakeScreen.script else None
        if isinstance(end, live.EncoderFailed):
            raise end
        yield "key", b"picture"
        broken, FakeScreen.after_picture = FakeScreen.after_picture, None
        if end or broken:
            raise end or broken
        await asyncio.sleep(60)

    async def send(self, m):
        FakeScreen.sent.append((m["t"], live.message(m) and m.get("a")))

    async def reset(self):
        pass

    async def release(self):
        FakeScreen.released += 1


@pytest.fixture
def web(store):
    phone = Phone()
    FakeScreen.script, FakeScreen.used, FakeScreen.qualities, FakeScreen.sent, FakeScreen.released = [], [], [], [], 0
    app = create_app(store, list_devices=lambda: [phone.info()], list_serials=lambda: ["fake"], device_factory=phone, live_screen=FakeScreen)
    client = TestClient(app, base_url="http://127.0.0.1:8000", headers={"accept": "application/json"})
    client.phone, client.store = phone, store
    return client


@contextlib.contextmanager
def page(web, quality=""):
    """The test client cancels the server when it leaves, sometimes before the server has cleaned up by itself."""
    with contextlib.suppress(concurrent.futures.CancelledError):
        with web.websocket_connect(f"/live?serial=fake&quality={quality}", headers=HOST) as socket:
            yield socket


def until(socket, wanted):
    seen = []
    for _ in range(20):
        seen.append(socket.receive_json())
        if wanted(seen[-1]):
            return seen
    raise AssertionError(seen)


def test_live_screen_connects_again_and_changes_the_encoder(web):
    FakeScreen.script = [live.EncoderFailed("codec"), live.NotReady("offline")]
    with page(web) as socket:
        seen = until(socket, lambda m: m.get("state") == "offline")
        assert [m["state"] for m in seen if "state" in m] == ["starting", "starting", "live", "offline"]
        until(socket, lambda m: m.get("state") == "live")
        assert FakeScreen.used == [None, "c2.android.avc.encoder", "c2.android.avc.encoder"]
    assert web.store.encoders() == {"fake": 1}, "the next start of UI Match knows it"


def test_a_device_that_encodes_with_its_cpu_sends_a_smaller_picture(web):
    live_now = lambda m: m.get("state") == "live"
    with page(web) as socket:
        assert {"quality": "sharp"} in until(socket, live_now)
    web.app.state.encoders["fake"] = 1
    with page(web) as socket:
        assert {"quality": "smooth"} in until(socket, live_now)
    with page(web, "sharp") as socket:  # the person decides
        until(socket, live_now)
    assert FakeScreen.qualities == ["sharp", "smooth", "sharp"]


def test_nobody_touches_the_device_while_a_test_runs(web):
    p = web.post("/projects", data={"name": "avn"}).json()["id"]
    with page(web) as socket:
        until(socket, lambda m: m.get("state") == "live")
        socket.send_json(TOUCH)
        with web.store.session() as s:
            run = Run(project_id=p, serial="fake", source="compose", status="RUNNING", heartbeat=time.time())
            s.add(run)
            s.commit()
        assert until(socket, lambda m: m.get("locked"))[-1]["locked"] == {"run": run.id}
        assert FakeScreen.released == 1
        sent = len(FakeScreen.sent)
        socket.send_json({"t": "key", "key": "home"})
        note = web.get("/running").text
        assert "Trợ lý đang chạy" in note and f'href="/runs/{run.id}"' in note
        assert web.get(f"/running?skip={run.id}").text.strip() == ""
        with web.store.session() as s:
            s.add_all(Run(project_id=p, source="compose", status="FAIL", finished=now()) for _ in range(2))
            s.commit()
        assert web.get("/running").text.count("run-note") == 1, "no old result while the project runs"
        with web.store.session() as s:
            row = s.get(Run, run.id)
            row.status = "PASS"
            s.add(row)
            s.commit()
        assert web.get("/running").text.count("run-note") == 1, "only the newest result"
        until(socket, lambda m: "locked" in m and not m["locked"])
        assert len(FakeScreen.sent) == sent


def test_a_still_screen_does_not_restart_the_encoder(monkeypatch):
    from ui_match.services import rtc
    monkeypatch.setattr(rtc, "STILL_S", 0)

    async def play():
        asked = []
        video = rtc.Video(lambda: asked.append(1))
        assert not video.repeat(), "nothing to show yet"
        video.feed("config", b"c")
        video.feed("key", b"k")
        video.feed("delta", b"d")  # encoders make a still picture better for a moment
        first = [await video.recv(), await video.recv()]
        assert video.repeat()
        packets = first + [await video.recv(), await video.recv()]
        assert [bytes(x) for x in packets] == [b"ck", b"d"] * 2 and len({x.pts // 100 for x in packets}) == 4
        assert video.repeat() and video.repeat() and video._queue.qsize() == 2, "not for ever"
        monkeypatch.setattr(rtc, "STILL_S", 60)
        assert not video.repeat(), "a picture was lost while the screen changes"
        assert not asked
        video.stop()
    asyncio.run(play())


def test_a_busy_device_keeps_its_connection_and_its_encoder(web, monkeypatch):
    from ui_match.routes import live as routes
    calls = []

    def testing(device):
        calls.append(1)
        if len(calls) < routes.PATIENCE:
            raise live.DeviceError("timeout")
        return False
    monkeypatch.setattr(live, "testing", testing)
    monkeypatch.setattr(routes, "CHECK_S", 0.01)
    FakeScreen.after_picture = live.EncoderFailed("codec")
    with page(web) as socket:
        until(socket, lambda m: m.get("state") == "live")
        until(socket, lambda m: m.get("state") == "live")
        while len(calls) < 6:
            time.sleep(0.05)
        assert FakeScreen.used == [None, None], "one end by the encoder after a picture, none by the unanswered checks"


def test_a_test_that_ui_match_did_not_start_locks_too(web):
    web.phone.tests = "  ActiveInstrumentation{1 com.example.test}"
    with page(web) as socket:
        assert until(socket, lambda m: m.get("locked"))[-1]["locked"] == {"run": None}


def test_a_device_that_starts_is_not_ready(web):
    web.phone.boot = ""
    with page(web) as socket:
        assert socket.receive_json() == {"state": "booting"}
    serials = []
    phone = Phone()
    with pytest.raises(live.NotReady):
        live.ready("192.168.1.5:5555", lambda: serials, lambda serial: phone)
    assert phone.connected == 1, "adb forgets a device on the network when it restarts"
    with pytest.raises(live.NotReady):
        live.ready("USB1", lambda: serials, lambda serial: phone)
    assert phone.connected == 1


def test_only_this_computer_unless_shared(store):
    from starlette.websockets import WebSocketDisconnect
    for shared, host, status in ((False, "192.168.1.9:8000", 403), (True, "192.168.1.9:8000", 200), (True, "ui-match.team.example", 200)):
        web = TestClient(create_app(store, shared=shared), base_url=f"http://{host}")
        assert web.get("/").status_code == status
        assert web.post("/projects", headers={"origin": "http://evil.example", "sec-fetch-site": "cross-site"}).status_code == 403
        if shared:  # a proxy in front of it, such as the ingress of a pod, may change the host
            assert web.post("/projects", data={"name": "a"}, headers={"origin": "https://ui-match.team.example", "accept": "application/json"}).status_code in (200, 400)
            continue
        with pytest.raises(WebSocketDisconnect), web.websocket_connect("/live?serial=fake", headers={"host": host, "origin": "http://evil.example"}) as socket:
            socket.receive_json()


def test_the_chosen_device_is_used_when_several_are_connected(web, tmp_path):
    from ui_match.cli import pick_devices
    p = web.post("/projects", data={"repo_dir": str(make_repo(tmp_path / "repo"))}).json()["id"]
    assert web.post(f"/projects/{p}/device", data={"serial": "fake"}).json() == {"device": "fake"}
    assert 'value="fake" checked' in web.get(f"/projects/{p}/run").text
    assert pick_devices(None, False, ["a", "fake"], "fake") == ["fake"]
    assert pick_devices(["a"], False, ["a", "fake"], "fake") == ["a"]
    assert pick_devices(None, True, ["a", "fake"], "fake") == ["a", "fake"]
    assert web.post(f"/projects/{p}/device/connect", data={"address": "-x"}).status_code == 400


def test_a_removed_device_stays_away_until_it_is_added_again(web):
    p = web.post("/projects", data={"name": "avn"}).json()["id"]
    at = f"/projects/{p}/device"
    web.post(at, data={"serial": "fake"})
    assert 'value="fake" aria-current="true"' in web.get(at).text and "Fake head unit" in web.get(at).text
    from ui_match.routes.common import forget_devices
    forget = lambda: forget_devices(SimpleNamespace(app=web.app))  # noqa: E731, as if some seconds passed
    web.app.state.list_devices, web.app.state.list_serials, back = lambda: [], lambda: [], (web.app.state.list_devices, web.app.state.list_serials)
    forget()
    assert "Fake head unit" in web.get(at).text and "Mất kết nối" in web.get(at).text, "a device that is off is still listed"
    web.app.state.list_devices, web.app.state.list_serials = back
    forget()
    with web.store.session() as s:
        run = Run(project_id=p, serial="fake", source="compose", status="RUNNING", heartbeat=time.time())
        s.add(run)
        s.commit()
        assert web.post(f"{at}/remove", data={"serial": "fake"}).status_code == 400
        run.status = "PASS"
        s.add(run)
        s.commit()
    assert web.post(f"{at}/remove", data={"serial": "fake"}).json() == {"removed": "fake"}
    assert web.get("/devices").json() == {"serials": []} and "Fake head unit" not in web.get(at).text
    assert "Fake head unit" not in web.get(f"/projects/{p}/run").text
    web.post(f"{at}/restore", data={"serial": "fake"})
    assert "Fake head unit" in web.get(at).text
    assert web.phone.connected == 0, "nothing to disconnect on USB"


def test_adding_a_network_device_again_connects_it(web):
    p = web.post("/projects", data={"name": "avn"}).json()["id"]
    paired = "adb-1000-xGQ._adb-tls-connect._tcp"
    before = web.phone.connected
    web.post(f"/projects/{p}/device/remove", data={"serial": paired})
    assert web.phone.connected == before - 1
    assert web.post(f"/projects/{p}/device/restore", data={"serial": paired}).json() == {"restored": paired}
    assert web.phone.connected == before
    assert web.post(f"/projects/{p}/device/restore", data={"serial": "10.0.0.9:5555"}).status_code == 400


# ---- Video over the WebSocket ----------------------------------------------------------------------------------

CODE = b"\0\0\0\1"
CONFIG = CODE + b"\x67\x42\xc0\x1e\x01\x02" + CODE + b"\x68\x03\x04"


def boxes(data: bytes) -> list[tuple[str, bytes]]:
    found = []
    while data:
        n = int.from_bytes(data[:4])
        assert 8 <= n <= len(data)
        found.append((data[4:8].decode(), data[8:n]))
        data = data[n:]
    return found


def test_h264_becomes_mp4():
    from ui_match.services import mp4
    movie = mp4.Movie()
    assert movie.feed(CODE + b"\x41\x01", False, (1920, 720), 0) == [], "nothing before the first key frame"
    head, first = movie.feed(CONFIG + CODE + b"\x65\x09\x09", True, (1920, 720), 1)
    assert movie.codec == "avc1.42c01e"
    assert [k for k, _ in boxes(head)] == ["ftyp", "moov"] and b"\x67\x42\xc0\x1e\x01\x02" in head and struct.pack(">HH", 1920, 720) in head
    (moof, _), (mdat, data) = boxes(first)
    assert (moof, mdat, data) == ("moof", "mdat", struct.pack(">I", 3) + b"\x65\x09\x09"), "the settings are only in the header"

    def at(piece):
        inner = dict(boxes(dict(boxes(boxes(piece)[0][1]))["traf"]))
        assert int.from_bytes(inner["trun"][8:12]) == piece.index(b"mdat") + 4, "where the picture begins"
        return int.from_bytes(inner["tfdt"][4:])
    times = [at(movie.feed(CODE + b"\x41\x01", False, (1920, 720), t)[0]) for t in (1.016, 1.017, 9)]
    assert times == [16, 21, 71], "as they came, but a still screen leaves no gap"
    assert len(movie.feed(CONFIG + CODE + b"\x65\x09", True, (1920, 720), 10)) == 1, "the same header is not sent again"
    assert len(movie.feed(CONFIG + CODE + b"\x65\x09", True, (720, 1920), 10)) == 2, "the display was turned"


def movie_viewer(monkeypatch):
    from ui_match.routes import live as routes

    class Socket:
        sent = []

        async def send_json(self, m):
            self.sent.append(m)

        async def send_bytes(self, b):
            self.sent.append(b)

    class Screen:
        resets = 0

        async def reset(self):
            Screen.resets += 1
    socket = Socket()
    socket.app = type("App", (), {"state": type("State", (), {"store": None})})
    socket.sent = []
    viewer = routes.Viewer(socket, "fake", 0)
    viewer.screen, viewer.size = Screen(), (1920, 720)
    return viewer, socket, Screen


def test_a_browser_without_webrtc_gets_the_picture_that_is_shown_now(monkeypatch):
    async def play():
        viewer, socket, screen = movie_viewer(monkeypatch)
        viewer.video.feed("config", CONFIG)
        viewer.video.feed("key", CODE + b"\x65\x09")
        viewer.start_movie()
        await asyncio.sleep(0.05)
        assert socket.sent[0] == {"codec": "avc1.42c01e"} and len(socket.sent) == 2 and not screen.resets
        for x in viewer.background:
            x.cancel()
    asyncio.run(play())


def test_a_slow_connection_skips_to_a_new_key_frame(monkeypatch):
    from ui_match.routes import live as routes

    async def play():
        viewer, socket, screen = movie_viewer(monkeypatch)
        viewer.start_movie()
        await asyncio.sleep(0.02)
        assert screen.resets == 1, "nothing was shown yet, so the device is asked"
        viewer.feed_movie("config", CONFIG)
        viewer.feed_movie("key", CODE + b"\x65\x09")
        for _ in range(routes.BEHIND * 2):  # the page answers nothing
            viewer.feed_movie("delta", CODE + b"\x41\x09")
            await asyncio.sleep(0)
        assert viewer.on_way <= routes.BEHIND + 1 and viewer.skipping and screen.resets == 1, "no key frame while the old pictures are on their way"
        viewer.on_way, viewer.last_reset = 0, 0.0
        viewer.feed_movie("delta", CODE + b"\x41\x09")
        await asyncio.sleep(0.02)
        assert screen.resets == 2
        before = len(socket.sent)
        viewer.feed_movie("key", CODE + b"\x65\x09")
        await asyncio.sleep(0.02)
        assert len(socket.sent) == before + 1 and not viewer.skipping
        for x in viewer.background:
            x.cancel()
    asyncio.run(play())
