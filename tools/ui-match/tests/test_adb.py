"""What UI Match says to adb and to the live screen on the device, without a device."""
import asyncio
import struct
import sys

import numpy as np
import pytest
from aiortc import RTCPeerConnection, RTCSessionDescription
from helpers import png
from test_device import DUMP, PASS, FakeAdb

from ui_match.services import device, live, process, rtc
from ui_match.services.process import Done


def phone(**answers) -> tuple[device.Device, FakeAdb]:
    adb = FakeAdb(**answers)
    return device.Device("S1", adb, "adb"), adb


# adb ----------------------------------------------------------------------------------------------------------------

def test_adb_is_found_in_the_path_or_in_the_sdk(monkeypatch, tmp_path):
    monkeypatch.setattr(device.shutil, "which", lambda name: "/bin/adb")
    assert device.find_adb() == "/bin/adb"
    monkeypatch.setattr(device.shutil, "which", lambda name: None)
    monkeypatch.delenv("ANDROID_SDK_ROOT", raising=False)
    monkeypatch.setenv("ANDROID_HOME", str(tmp_path))
    with pytest.raises(device.DeviceError, match="Không tìm thấy adb"):
        device.find_adb()
    exe = tmp_path / "platform-tools" / ("adb.exe" if device.os.name == "nt" else "adb")
    exe.parent.mkdir()
    exe.touch()
    assert device.find_adb() == str(exe)


def test_a_device_that_does_not_answer_does_not_hide_the_others():
    def adb(argv, **kw):
        line = " ".join(argv)
        if line.endswith("devices"):
            return Done(0, b"List of devices attached\nGOOD\tdevice\nBUSY\tdevice\n")
        if "BUSY" in line:
            return Done(1, b"", timed_out=True)
        return Done(0, b"Physical size: 800x480" if "size" in line else b"Physical density: 160" if "density" in line else b"16")
    found = device.list_devices(adb, "adb")
    assert [(d.serial, d.width_px, d.density_dpi, d.android) for d in found] == [("GOOD", 800, 160, "16")]
    assert found[0].as_dict()["width_dp"] == 800
    with pytest.raises(device.DeviceError, match="adb devices bị lỗi: no server"):
        device.list_serials(lambda argv, **kw: Done(1, b"no server"), "adb")


@pytest.mark.parametrize("ask, answers, words", [
    (lambda d: d.info(), {}, "độ phân giải"),
    (lambda d: d.screenshot(), {"screencap": "permission denied"}, "permission denied"),
    (lambda d: d.ui_dump(), {"uiautomator": "ERROR: could not get idle state"}, "idle state"),
    (lambda d: d.current_user(), {"get-current-user": "Killed"}, "Killed"),
    (lambda d: d.install(device.Path("app.apk")), {"install": "INSTALL_FAILED_NO_SPACE"}, "NO_SPACE"),
    (lambda d: d.pull_capture("com.a", "0", "home"), {}, "không có file home.png"),
    (lambda d: device._tree("<hierarchy"), {}, "XML hỏng"),
])
def test_every_problem_of_a_device_is_explained(ask, answers, words):
    d, _ = phone(**answers)
    with pytest.raises(device.DeviceError, match=words):
        ask(d)


def test_a_device_on_the_network():
    d, adb = phone(**{"connect S1": "connected to S1\n"})
    assert d.connect() == "connected to S1"
    d.disconnect()
    assert [c[1] for c in adb.calls] == ["disconnect", "connect", "disconnect"], "adb would keep a dead connection"


def test_quick_capture_without_an_app_in_front_or_of_another_display():
    size = {"wm_size": "Physical size: 800x480", "wm_density": "Physical density: 160", "screencap": png(), "cat": DUMP}
    d, _ = phone(**size)
    _, data = d.capture("home")
    assert data["app"] == {"package": None, "version": None} and data["elements"]
    d, adb = phone(**size)
    _, data = d.capture("home", "4619", False)
    assert data["elements"] == [] and any("4619" in c for c in adb.calls), "uiautomator only sees the first display"


def test_quick_capture_takes_only_the_app():
    dump = """<hierarchy><node package="com.a" bounds="[0,40][800,440]" text=""><node package="com.a" bounds="[10,50][110,80]" text="Hi"/></node>
<node package="com.android.systemui" bounds="[0,0][800,40]" text="12:00"/></hierarchy>"""
    d, _ = phone(wm_size="Physical size: 800x480", wm_density="Physical density: 160", screencap=png(), cat=dump,
                 dumpsys_activity="topResumedActivity=ActivityRecord{1 u0 com.a/.Main t5}")
    image, data = d.capture("home")
    assert data["display"]["height_px"] == 400 and struct.unpack(">II", image[16:24]) == (800, 400)
    assert [e["bounds_dp"]["y"] for e in data["elements"] if e["text"]] == [10]


def test_compose_tests_run_as_the_user_of_the_car():
    d, adb = phone(instrument=PASS + "INSTRUMENTATION_CODE: -1\n", install="Success", **{"get-current-user": "10", "id -u": "0", "ui-match/home.": b"data"})
    d.install(device.Path("app.apk"))
    assert d.current_user() == "10"
    seen = []
    assert d.instrument("com.a.test", "10", on_test=lambda *a: seen.append(a), **{"class": "com.a.T"}).results == {"com.a.T#ok": ("PASS", "")}
    d.clear_capture("com.a", "10", "home")
    assert d.pull_capture("com.a", "10", "home") == (b"data", b"data")
    said = [" ".join(c) for c in adb.calls]
    assert any("--user 10 -e class com.a.T com.a.test/androidx.test.runner.AndroidJUnitRunner" in x for x in said)
    assert any("rm -f /data/media/10/Android/data/com.a/files/ui-match/home.json" in x for x in said)
    d, adb = phone(cat=b"data")
    d.clear_capture("com.a", "0", "home")
    assert not any("root" in c for c in adb.calls) and "/sdcard/Android/data/com.a" in " ".join(adb.calls[-1])


def test_root_is_only_asked_for_when_it_is_needed():
    d, adb = phone(**{"id -u": "2000"}, root="adbd cannot run as root in production builds")
    with pytest.raises(device.DeviceError, match="production builds"):
        d.clear_capture("com.a", "10", "home")
    assert ["adb", "-s", "S1", "root"] in adb.calls


# Programs -------------------------------------------------------------------------------------------------------------

def test_what_a_program_writes_to_the_error_stream():
    code = "import sys; print('out'); print('bad', file=sys.stderr); sys.exit(%d)"
    assert process.run([sys.executable, "-c", code % 0], merge_errors=False).text.split() == ["out"], "a picture must stay clean"
    assert process.run([sys.executable, "-c", code % 3], merge_errors=False).text.split() == ["out", "bad"]


def test_a_program_that_ended_by_itself_can_be_stopped(monkeypatch):
    if process.os.name == "nt":
        pytest.skip("Windows uses taskkill")

    def gone(*a):
        raise ProcessLookupError
    p = process.subprocess.Popen([sys.executable, "-c", ""])
    p.wait()
    monkeypatch.setattr(process.os, "killpg", gone)
    process._kill(p)


# The live screen --------------------------------------------------------------------------------------------------------

def packet(flags: int, data: bytes) -> bytes:
    return struct.pack(">QI", flags, len(data)) + data


SIZE = struct.pack(">Q", live.SESSION)[:4] + struct.pack(">ii", 800, 480)
STREAM = struct.pack(">I", live.H264) + SIZE + packet(live.CONFIG, b"config") + packet(live.KEY, b"key") + packet(5, b"delta")


class Scrcpy:
    """The device's side: `stream` goes over the first connection, what comes over the second one is kept."""

    def __init__(self, stream=STREAM, says="", lives=1.0, push=0, forward=None, refuse=0):
        self.stream, self.says, self.lives, self.push, self.forward, self.refuse = stream, says, lives, push, forward, refuse
        self.heard, self.calls, self.connections = b"", [], 0

    async def __aenter__(self):
        self.server = await asyncio.start_server(self.accept, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *_):
        self.server.close()

    async def accept(self, reader, writer):
        self.connections += 1
        if self.connections <= self.refuse:
            return writer.close()
        if self.connections == self.refuse + 1:
            writer.write(b"\0" + self.stream)
            await writer.drain()
            await asyncio.sleep(0.3)
            writer.close()
        else:
            while data := await reader.read(100):
                self.heard += data

    def adb(self, *args, timeout=0):
        self.calls.append(args)
        if args[0] == "push":
            return Done(self.push, b"no space")
        if args[1] == "--remove":
            raise device.DeviceError("gone")
        return Done(0, str(self.forward or self.port).encode())

    def argv(self, *args):
        self.calls.append(args)
        return [sys.executable, "-c", f"import time; print({self.says!r}, flush=True); time.sleep({self.lives})"]


def watch(scrcpy, play=None, **options):
    """Everything the screen gives until its connection ends, and how it ended."""
    async def go():
        seen = []
        async with scrcpy:
            try:
                async with live.Screen(scrcpy, **options) as screen:
                    if play:
                        await play(screen)
                    async for x in screen.packets():
                        seen.append(x)
            except (device.DeviceError, live.NotReady) as e:
                return seen, e
    return asyncio.run(asyncio.wait_for(go(), 30))


def test_video_from_the_device_and_touches_to_it():
    scrcpy = Scrcpy(refuse=1)
    touch = {"t": "touch", "a": 0, "id": 1, "x": 5, "y": 5, "w": 800, "h": 480}

    async def play(screen):
        await screen.send({**touch, "a": 2, "id": 9})  # its start was never sent
        await screen.send(touch)
        await screen.send({**touch, "a": 2, "x": 6})
        await screen.send({**touch, "a": 1})
        await screen.send({**touch, "id": 2})
        await screen.reset()
        await screen.release()
    seen, end = watch(scrcpy, play, display=1, wake=True, encoder="c2.android.avc.encoder", quality="smooth")
    assert seen == [("size", struct.pack(">ii", 800, 480)), ("config", b"config"), ("key", b"key"), ("delta", b"delta")]
    assert isinstance(end, live.NotReady), "it went away without a word"
    assert len(scrcpy.heard) == 5 * 32 + 1 and scrcpy.heard.count(b"\x11") >= 1
    started = scrcpy.calls[2]
    assert {"max_size=960", "video_bit_rate=8000000", "display_id=1", "power_on=true", "video_encoder=c2.android.avc.encoder"} <= set(started)
    assert scrcpy.calls[-1][:2] == ("forward", "--remove")


@pytest.mark.parametrize("scrcpy, kind, words", [
    (Scrcpy(push=1), device.DeviceError, "no space"),
    (Scrcpy(forward="error"), device.DeviceError, "adb forward"),
    (Scrcpy(says="ERROR: Encoding error: codec failed", lives=0.5), live.EncoderFailed, "codec failed"),
    (Scrcpy(says="java.lang.SecurityException: no", lives=0.5), device.DeviceError, "SecurityException"),
    (Scrcpy(stream=b"\0\0\0\1", lives=0.5), live.NotReady, "offline"),
    (Scrcpy(refuse=99, lives=0.3), device.DeviceError, "không có phản hồi"),
])
def test_how_a_live_screen_ends(scrcpy, kind, words):
    _, end = watch(scrcpy)
    assert type(end) is kind and words in str(end)


def test_a_finger_is_lifted_when_the_page_closes(monkeypatch):
    async def go():
        async with Scrcpy(lives=60) as scrcpy:
            async with live.Screen(scrcpy) as screen:
                wait = screen._process.wait
                monkeypatch.setattr(screen._process, "wait", lambda timeout=None: wait(timeout and 0.1))
                await screen.send({"t": "touch", "a": 0, "id": 1, "x": 5, "y": 5, "w": 800, "h": 480})
            await asyncio.sleep(0.1)
            assert len(scrcpy.heard) == 64 and scrcpy.heard[33] == live.UP
            assert screen._process.returncode, "a server that stays is stopped"
    asyncio.run(asyncio.wait_for(go(), 30))


def test_a_connection_that_broke_does_not_stop_the_cleaning():
    async def go():
        async with Scrcpy() as scrcpy:
            async with live.Screen(scrcpy) as screen:
                await screen.send({"t": "touch", "a": 0, "id": 1, "x": 5, "y": 5, "w": 800, "h": 480})

                async def broken():
                    raise ConnectionResetError
                screen._control[1].drain = broken
            assert scrcpy.calls[-1][:2] == ("forward", "--remove")
    asyncio.run(asyncio.wait_for(go(), 30))


def test_only_real_displays_are_offered():
    d, _ = phone(dumpsys_display='mBaseDisplayInfo=DisplayInfo{"Center, displayId 0", x}\nmBaseDisplayInfo=DisplayInfo{"Cluster", displayId 2}\n'
                                 'mBaseDisplayInfo=DisplayInfo{"scrcpy, displayId 5", x}')
    assert live.displays(d) == [{"id": 0, "name": "Center"}, {"id": 2, "name": "Cluster"}]


# WebRTC -----------------------------------------------------------------------------------------------------------------

def test_a_page_that_is_behind_gets_a_new_picture():
    async def go():
        asked = []
        video = rtc.Video(lambda: asked.append(1))
        video.feed("delta", b"early")
        assert video._queue.empty(), "nothing can be shown before a whole picture"
        video.feed("key", b"k")
        for _ in range(rtc.BEHIND + 1):
            video.feed("delta", b"d")
        assert asked == [1] and video._queue.empty()
        waiting = asyncio.create_task(video.recv())
        await asyncio.sleep(1.1)
        video.feed("key", b"new")
        assert bytes(await waiting) == b"new"
        video.stop()
    asyncio.run(asyncio.wait_for(go(), 10))


def test_the_offer_of_a_browser_is_answered():
    async def go():
        page = RTCPeerConnection()
        page.addTransceiver("video", direction="recvonly")
        await page.setLocalDescription(await page.createOffer())
        video = rtc.Video(lambda: None)
        peer, sdp = await rtc.answer(page.localDescription.sdp, "127.0.0.1", video, lambda: None)
        assert "H264" in sdp
        await page.setRemoteDescription(RTCSessionDescription(sdp, "answer"))
        await peer.close()
        await page.close()
        with pytest.raises(Exception):
            await rtc.answer("nonsense", "127.0.0.1", rtc.Video(lambda: None), lambda: None)
    asyncio.run(asyncio.wait_for(go(), 20))


def test_a_picture_is_read_as_rgb(tmp_path):
    from ui_match.services import normalize
    (tmp_path / "x.png").write_bytes(png())
    image = normalize.load_rgb(tmp_path / "x.png")
    assert image.shape == (480, 800, 3) and image.dtype == np.uint8
