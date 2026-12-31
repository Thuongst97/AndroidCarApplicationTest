"""The live screen of a device: video from it, and touches and keys to it.

The device runs scrcpy-server (Apache 2.0, see vendor/), which adb starts and which leaves nothing installed.
It speaks the protocol of exactly its own version, so the two constants below change together."""
from __future__ import annotations

import asyncio
import re
import secrets
import struct
import subprocess
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path

from .device import Device, DeviceError, list_serials

VERSION = "4.0"
SERVER = Path(__file__).resolve().parent.parent / "vendor" / f"scrcpy-server-v{VERSION}"
START_S = 60  # a real device needs about one second, an emulator without a hardware accelerator much more
MAX_SIZE = 1920
# The longest side of the video (0: as large as the display) and its bits per second. A device that encodes with its CPU gets behind at the full size: a Raspberry Pi 4 makes
# about 5 pictures per second of 1920x720, and 10 of 960x360.
QUALITY = {"sharp": (0, 20_000_000), "smooth": (960, 8_000_000)}
H264 = 0x68323634
# None is the one the device prefers. On some boards that one fails at the first picture (seen on a Raspberry Pi 4 with
# Android 16), and then the encoder that every Android has takes over. The second name is for Android 9 and older.
ENCODERS = (None, "c2.android.avc.encoder", "OMX.google.h264.encoder")
SESSION, CONFIG, KEY = 1 << 63, 1 << 62, 1 << 61

DOWN, UP, MOVE = 0, 1, 2
KEYS = {"back": 4, "home": 3, "recents": 187, "Enter": 66, "Backspace": 67, "Delete": 112, "Tab": 61, "Escape": 111,
        "ArrowUp": 19, "ArrowDown": 20, "ArrowLeft": 21, "ArrowRight": 22}
NETWORK = re.compile(r"[\w.\-]+:\d{1,5}")


class EncoderFailed(DeviceError):
    """Worth trying again with the next one of ENCODERS."""


class NotReady(Exception):
    """The device is away for now, for example because it restarts. Trying again makes sense."""


def ready(serial: str, serials=list_serials, make=Device) -> Device:
    """The device, once Android has started completely."""
    if serial not in serials():
        if NETWORK.fullmatch(serial):  # adb forgets devices on the network when they restart
            make(serial).connect()
        if serial not in serials():
            raise NotReady("offline")
    device = make(serial)
    if device.shell("getprop", "sys.boot_completed", timeout=15) != "1":
        raise NotReady("booting")
    return device


def displays(device: Device) -> list[dict]:
    """Displays as apps know them (0 is the main one), unlike the hardware ids that screencap needs."""
    found = {}
    for name, number in re.findall(r'mBaseDisplayInfo=DisplayInfo\{"([^"]*)"(?:, displayId (\d+))?', device.shell("dumpsys", "display", timeout=20)):
        if name.startswith("scrcpy"):  # made by another open live screen
            continue
        found.setdefault(number or "0", re.sub(r", displayId \d+$", "", name))
    return [{"id": int(k), "name": v} for k, v in sorted(found.items(), key=lambda x: int(x[0]))]


def testing(device: Device) -> bool:
    """Whether any instrumentation test runs, also one that UI Match did not start."""
    return "ActiveInstrumentation{" in device.shell("dumpsys", "activity", "processes", timeout=20)


# ---- Messages to the device ----------------------------------------------------------------------------

def _int(value, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise ValueError(value)
    return int(value)


def message(m: dict) -> bytes:
    """What the page sent, in the form that the device reads. ValueError for anything unexpected."""
    kind = m.get("t")
    if kind in ("touch", "scroll"):
        w, h = _int(m.get("w"), 1, 0xFFFF), _int(m.get("h"), 1, 0xFFFF)
        at = struct.pack(">iiHH", _int(m.get("x"), 0, w), _int(m.get("y"), 0, h), w, h)
        if kind == "scroll":
            return struct.pack(">B", 3) + at + struct.pack(">hhi", _int(m.get("dx"), -1, 1) * 0x7FF, _int(m.get("dy"), -1, 1) * 0x7FF, 0)
        action = _int(m.get("a"), DOWN, MOVE)
        return struct.pack(">BBq", 2, action, _int(m.get("id"), 0, 1 << 40)) + at + struct.pack(">Hii", 0 if action == UP else 0xFFFF, 0, 0)
    if kind == "key" and m.get("key") in KEYS:
        return b"".join(struct.pack(">BBiii", 0, action, KEYS[m["key"]], 0, 0) for action in (DOWN, UP))
    if kind == "text" and isinstance(m.get("text"), str) and 0 < len(m["text"]) <= 50:
        data = m["text"].encode()
        return struct.pack(">Bi", 1, len(data)) + data
    raise ValueError(kind)


# ---- One connection --------------------------------------------------------------------------------------

class Screen:
    """Use as `async with`. `packets()` gives (kind, data): size, config, key or delta."""

    def __init__(self, device: Device, display: int = 0, wake: bool = False, encoder: str | None = None, quality: str = "sharp"):
        self.device, self.display, self.wake, self.encoder, self.quality = device, display, wake, encoder, quality
        self._port = self._process = self._video = self._control = self._drain = None
        self._log = tempfile.TemporaryFile()
        self._held: dict[int, dict] = {}

    async def __aenter__(self) -> "Screen":
        try:
            await self._open()
        except BaseException:
            await self.close()
            raise
        return self

    async def __aexit__(self, *_) -> None:
        await self.close()

    async def _open(self) -> None:
        scid = f"{secrets.randbelow(1 << 31):08x}"
        # Its own copy for every connection: the server deletes the file when it ends.
        remote = f"/data/local/tmp/ui-match-{scid}.jar"
        await asyncio.to_thread(self._push, remote)
        said = await asyncio.to_thread(lambda: self.device.adb("forward", "tcp:0", f"localabstract:scrcpy_{scid}", timeout=15))
        if said.code or not said.text.strip().isdigit():
            raise DeviceError(f"adb forward bị lỗi: {said.text.strip()[:200]}")
        self._port = int(said.text)
        size, bits = QUALITY[self.quality]
        self._process = subprocess.Popen(  # without a limit for the pictures per second: as many as the display shows
            self.device.argv("shell", f"CLASSPATH={remote}", "app_process", "/", "com.genymobile.scrcpy.Server", VERSION, f"scid={scid}",
                             "log_level=info", "audio=false", "tunnel_forward=true", "send_device_meta=false", "clipboard_autosync=false",
                             f"max_size={size}", f"video_bit_rate={bits}", "min_size_alignment=2", f"display_id={self.display}", f"power_on={str(self.wake).lower()}",
                             *([f"video_encoder={self.encoder}"] if self.encoder else [])),
            stdin=subprocess.DEVNULL, stdout=self._log, stderr=self._log)
        self._video = await self._connect()
        self._control = await asyncio.open_connection("127.0.0.1", self._port)
        self._drain = asyncio.create_task(self._ignore(self._control[0]))
        codec = int.from_bytes(await self._read(4))
        if codec != H264:
            raise await self._ended()

    def _push(self, remote: str) -> None:
        done = self.device.adb("push", str(SERVER), remote, timeout=60)
        if done.code:
            raise DeviceError(f"Không chép được tệp xem màn hình sang thiết bị: {done.text.strip()[:200]}")

    async def _connect(self):
        """adb accepts the connection at once; the first byte says that the device did too."""
        for _ in range(START_S * 10):
            if self._process.poll() is not None:
                break
            reader, writer = await asyncio.open_connection("127.0.0.1", self._port)
            if await reader.read(1):
                return reader, writer
            writer.close()
            await asyncio.sleep(0.1)
        raise DeviceError(f"Thiết bị không gửi được hình trực tiếp: {self._problem() or 'không có phản hồi'}")

    def _problem(self) -> str | None:
        """What the server on the device said before it ended."""
        self._log.seek(0)
        lines = self._log.read().decode("utf-8", "replace").splitlines()
        return next((x.strip()[:300] for x in lines if "ERROR" in x or "Exception" in x), None)

    async def _ended(self) -> Exception:
        """The device went away, or its encoder failed: then the server says so and ends."""
        try:
            await asyncio.to_thread(self._process.wait, 2)
        except subprocess.TimeoutExpired:
            pass
        problem = self._problem()
        if problem and re.search(r"encod|codec", problem, re.I):
            return EncoderFailed(f"Thiết bị không gửi được hình trực tiếp: {problem}")
        return DeviceError(f"Thiết bị không gửi được hình trực tiếp: {problem}") if problem else NotReady("offline")

    @staticmethod
    async def _ignore(reader) -> None:
        while await reader.read(4096):
            pass

    async def _read(self, n: int) -> bytes:
        try:
            return await self._video[0].readexactly(n)
        except (asyncio.IncompleteReadError, OSError):
            raise await self._ended() from None

    async def packets(self) -> AsyncIterator[tuple[str, bytes]]:
        while True:
            head = await self._read(12)
            flags = int.from_bytes(head[:8])
            if flags & SESSION:
                yield "size", head[4:12]
                continue
            data = await self._read(int.from_bytes(head[8:]))
            yield "config" if flags & CONFIG else "key" if flags & KEY else "delta", data

    async def send(self, m: dict) -> None:
        data = message(m)
        if m["t"] == "touch":
            if m["a"] == DOWN:
                self._held[m["id"]] = m
            elif m["id"] not in self._held:
                return  # its start was refused, so the rest means nothing
            elif m["a"] == UP:
                del self._held[m["id"]]
            else:
                self._held[m["id"]] = m
        self._control[1].write(data)
        await self._control[1].drain()

    async def reset(self) -> None:
        """Asks for a new key frame."""
        self._control[1].write(b"\x11")
        await self._control[1].drain()

    async def release(self) -> None:
        """Lifts every finger, so that a test never starts with one on the screen."""
        for m in list(self._held.values()):
            await self.send({**m, "a": UP})

    async def close(self) -> None:
        if self._held and self._control:
            try:
                await self.release()
            except OSError:
                pass
        if self._drain:
            self._drain.cancel()
        for pair in (self._control, self._video):
            if pair:
                pair[1].close()  # the server on the device ends by itself when its connections close
        await asyncio.to_thread(self._clean)

    def _clean(self) -> None:
        if self._process:
            try:
                self._process.wait(3)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()
        if self._port:
            try:
                self.device.adb("forward", "--remove", f"tcp:{self._port}", timeout=10)
            except DeviceError:
                pass  # a device that is gone has no forwards left
        self._log.close()
