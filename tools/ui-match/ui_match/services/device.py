"""Everything that talks to a device through adb."""
from __future__ import annotations

import io
import os
import re
import shutil
import xml.etree.ElementTree as ET
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

from PIL import Image

from .elements import Node, flatten
from .normalize import px_to_dp
from .process import Done, run

LISTED_S = 6  # a page does not wait longer for a device whose connection is gone
PNG = b"\x89PNG\r\n\x1a\n"
PACKAGE = re.compile(r"[A-Za-z][\w]*(\.[A-Za-z][\w]*)+")


class DeviceError(RuntimeError):
    """Shown to the user; a run reports it as ERROR."""


def find_adb() -> str:
    found = shutil.which("adb")
    for var in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if not found and os.environ.get(var):
            exe = Path(os.environ[var]) / "platform-tools" / ("adb.exe" if os.name == "nt" else "adb")
            found = str(exe) if exe.is_file() else None
    if not found:
        raise DeviceError("Không tìm thấy adb. Cài Android platform-tools và thêm vào PATH, hoặc đặt ANDROID_HOME.")
    return found


@dataclass
class DeviceInfo:
    serial: str
    model: str
    width_px: int
    height_px: int
    density_dpi: int
    build: str
    displays: list[dict]
    android: str = ""

    def as_dict(self) -> dict:
        return {**asdict(self), "width_dp": round(px_to_dp(self.width_px, self.density_dpi)),
                "height_dp": round(px_to_dp(self.height_px, self.density_dpi))}


Runner = Callable[..., Done]


def list_serials(runner: Runner = run, adb: str | None = None) -> list[str]:
    done = runner([adb or find_adb(), "devices"], timeout=20)
    if done.code:
        raise DeviceError(f"adb devices bị lỗi: {done.text.strip()[:300]}")
    rows = (line.split("\t") for line in done.text.splitlines()[1:])
    return [r[0] for r in rows if len(r) == 2 and r[1].strip() == "device"]


def list_devices(runner: Runner = run, adb: str | None = None) -> list[DeviceInfo]:
    """The devices that answer. One that is still starting must not hide the others."""
    def ask(serial: str) -> DeviceInfo | None:
        try:
            return Device(serial, runner, adb).info(timeout=LISTED_S)
        except DeviceError:
            return None
    serials = list_serials(runner, adb)
    with ThreadPoolExecutor(8) as pool:
        return [d for d in pool.map(ask, serials) if d]


class Device:
    def __init__(self, serial: str, runner: Runner = run, adb: str | None = None, tick=None):
        self.serial, self._run, self._adb, self._tick = serial, runner, adb or find_adb(), tick

    def argv(self, *args: str) -> list[str]:
        return [self._adb, "-s", self.serial, *args]

    def disconnect(self) -> None:
        """For a device on the network. One on USB has no connection that adb could end."""
        self._run([self._adb, "disconnect", self.serial], timeout=10)

    def connect(self) -> str:
        """For a device on the network, whose serial is its address. Returns what adb said."""
        # After a restart adb still holds the dead connection and would answer "already connected".
        self._run([self._adb, "disconnect", self.serial], timeout=10)
        return self._run([self._adb, "connect", self.serial], timeout=15).text.strip()[:200]

    def adb(self, *args: str, timeout: float = 60, **kw) -> Done:
        done = self._run(self.argv(*args), timeout=timeout, tick=self._tick, **kw)
        if done.timed_out:
            raise DeviceError(f"Thiết bị {self.serial} không trả lời sau {timeout:g} giây (adb {args[0]}).")
        return done

    def shell(self, *args: str, timeout: float = 60) -> str:
        return self.adb("shell", *args, timeout=timeout).text.strip()

    def info(self, timeout: float = 60) -> DeviceInfo:
        def shell(*args: str) -> str:
            return self.shell(*args, timeout=timeout)

        size, density = shell("wm", "size"), shell("wm", "density")
        sizes = re.findall(r"(\d+)x(\d+)", size)
        densities = re.findall(r"density:\s*(\d+)", density)
        if not sizes or not densities:
            raise DeviceError(f"Không đọc được độ phân giải của {self.serial}. Thử rút cáp và cắm lại.")
        # The last line is the override, when there is one.
        width, height = (int(v) for v in sizes[-1])
        ids = re.findall(r"^Display (\d+) .*?(?:displayName=\"([^\"]*)\")?\s*$", shell("dumpsys", "SurfaceFlinger", "--display-id"), re.M)
        return DeviceInfo(self.serial, shell("getprop", "ro.product.model") or self.serial, width, height, int(densities[-1]),
                          shell("getprop", "ro.build.display.id"),
                          [{"id": i, "name": n or f"Màn hình {k + 1}"} for k, (i, n) in enumerate(ids)],
                          shell("getprop", "ro.build.version.release"))

    # Quick capture ------------------------------------------------------------------------------------

    def screenshot(self, display: str | None = None) -> bytes:
        if display is not None and not display.isdigit():
            raise DeviceError("Mã màn hình không hợp lệ.")
        out = self.adb("exec-out", "screencap", *(("-d", display) if display else ()), "-p", merge_errors=False).out
        start = out.find(PNG)  # some devices print a warning about multiple displays first
        if start < 0:
            raise DeviceError(f"screencap không trả về ảnh: {out[:200].decode('utf-8', 'replace').strip()}")
        return out[start:]

    def ui_dump(self) -> str:
        remote = "/data/local/tmp/ui-match.xml"
        said = self.shell("uiautomator", "dump", remote, timeout=90)
        xml = self.adb("exec-out", "cat", remote, merge_errors=False).out.decode("utf-8", "replace")
        self.shell("rm", "-f", remote)
        if "<hierarchy" not in xml:
            raise DeviceError(f"uiautomator không đọc được màn hình: {said[:200]}. Màn hình đang chạy animation thì chờ dừng rồi chụp lại.")
        return xml[xml.index("<hierarchy"):]

    def foreground(self) -> tuple[str | None, str | None]:
        m = re.search(r"(?:topResumedActivity|mResumedActivity|ResumedActivity)[:=]\s*ActivityRecord\{\S+ \S+ ([\w.]+)/",
                      self.shell("dumpsys", "activity", "activities"))
        if not m:
            return None, None
        v = re.search(r"versionName=(\S+)", self.shell("dumpsys", "package", m[1]))
        return m[1], v[1] if v else None

    def capture(self, screen_id: str, display: str | None = None, first_display: bool = True, whole: bool = False) -> tuple[bytes, dict]:
        """Image first, then the elements: uiautomator only reads the default display. Only the app that is open counts,
        not the bars and the other apps that a car shows around it, unless `whole` is set."""
        info = self.info()
        png = self.screenshot(display)
        width, height = int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")
        package, version = self.foreground()
        elements = []
        if first_display:
            xml = self.ui_dump()
            area = None if whole or not package else app_area(xml, package, width, height)
            if area:
                png, (width, height) = crop(png, area), (area[2] - area[0], area[3] - area[1])
            elements = parse_ui_dump(xml, info.density_dpi, package if area else None, area)
        return png, {
            "schema_version": 1, "screen_id": screen_id, "source": "uiautomator",
            "app": {"package": package, "version": version},
            "display": {"width_px": width, "height_px": height, "density_dpi": info.density_dpi},
            "elements": elements,
        }

    # Compose tests --------------------------------------------------------------------------------------

    def install(self, apk: Path) -> None:
        done = self.adb("install", "-r", "-t", "-g", str(apk), timeout=300)
        if done.code or "Success" not in done.text:
            raise DeviceError(f"Không cài được {apk.name}: {done.text.strip()[-300:]}")

    def current_user(self) -> str:
        """Android Automotive runs apps as user 10 or higher."""
        user = self.shell("am", "get-current-user")
        if not user.isdigit():
            raise DeviceError(f"Không đọc được user hiện tại của thiết bị: {user[:200]}")
        return user

    def instrument(self, test_package: str, user: str, timeout: float = 300, on_test=None, **args: str) -> "TestRun":
        """`on_test(finished, total, name)` is called when a test starts."""
        extra = [x for k, v in args.items() for x in ("-e", k, v)]
        done = self.adb("shell", "am", "instrument", "-w", "-r", "--user", user, *extra,
                        f"{test_package}/androidx.test.runner.AndroidJUnitRunner", timeout=timeout, **({"on_line": started_tests(on_test)} if on_test else {}))
        return parse_instrumentation(done.text)

    def _capture_dirs(self, package: str, user: str) -> list[str]:
        tail = f"Android/data/{package}/files/ui-match"
        return [f"/sdcard/{tail}"] if user == "0" else [f"/data/media/{user}/{tail}"]

    def clear_capture(self, package: str, user: str, screen_id: str) -> None:
        """So that a failed test can never be judged by an older capture."""
        for folder in self._capture_dirs(package, user):
            self._as_root_if_needed(user)
            self.shell("rm", "-f", f"{folder}/{screen_id}.json", f"{folder}/{screen_id}.png")

    def pull_capture(self, package: str, user: str, screen_id: str) -> tuple[bytes, bytes]:
        folder = self._capture_dirs(package, user)[0]
        found = []
        for ext in ("png", "json"):
            done = self.adb("exec-out", "cat", f"{folder}/{screen_id}.{ext}", merge_errors=False)
            if done.code or not done.out or done.out.startswith(b"cat: "):
                raise DeviceError(f"Kiểm thử đã chạy nhưng không có tệp {screen_id}.{ext} trên thiết bị ({folder}).")
            found.append(done.out)
        return found[0], found[1]

    def _as_root_if_needed(self, user: str) -> None:
        if user == "0" or self.shell("id", "-u") == "0":
            return
        said = self.adb("root").text
        self.adb("wait-for-device")
        if self.shell("id", "-u") != "0":
            raise DeviceError(f"Ứng dụng chạy ở user {user} nên cần adb root để lấy tệp, nhưng thiết bị từ chối: {said.strip()[:200]}")


# ---- Parsers ---------------------------------------------------------------------------------------------

def _tree(xml: str) -> ET.Element:
    try:
        return ET.fromstring(xml)
    except ET.ParseError:
        raise DeviceError("uiautomator trả về XML hỏng. Thử chụp lại.") from None


def _bounds(e: ET.Element) -> tuple[int, ...]:
    return tuple(int(v) for v in re.findall(r"-?\d+", e.get("bounds", "[0,0][0,0]")))


def app_area(xml: str, package: str, width: int, height: int) -> tuple[int, int, int, int] | None:
    """Where the content of the app is on the screen, in px. None when that is not known."""
    nodes = [e for e in _tree(xml).iter("node") if e.get("package") == package]
    content = next((e for e in nodes if e.get("resource-id") == "android:id/content"), nodes[0] if nodes else None)
    if content is None:
        return None
    x0, y0, x1, y1 = _bounds(content)
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, width), min(y1, height)
    return (x0, y0, x1, y1) if x1 > x0 and y1 > y0 else None


def crop(png: bytes, area: tuple[int, int, int, int]) -> bytes:
    out = io.BytesIO()
    with Image.open(io.BytesIO(png)) as im:
        im.crop(area).save(out, "PNG")
    return out.getvalue()


def parse_ui_dump(xml: str, density_dpi: int, package: str | None = None, area: tuple[int, ...] | None = None) -> list[dict]:
    """With a package, only the elements of that app, placed inside `area`."""
    left, top = area[:2] if area else (0, 0)

    def build(e: ET.Element) -> Node:
        x0, y0, x1, y1 = (v - o for v, o in zip(_bounds(e), (left, top, left, top)))
        x, y, w, h = (round(px_to_dp(v, density_dpi), 2) for v in (x0, y0, x1 - x0, y1 - y0))
        rid = e.get("resource-id") or ""
        node = Node({"x": x, "y": y, "w": w, "h": h}, tag=rid.rsplit(":id/", 1)[-1] or None,
                    text=e.get("text") or None, visible=w > 0 and h > 0)
        node.children = [build(c) for c in e if belongs(c)]
        return node

    def belongs(e: ET.Element) -> bool:
        return package is None or e.get("package") == package

    root = Node({"x": 0, "y": 0, "w": 0, "h": 0}, visible=False, children=[build(c) for c in _tree(xml) if belongs(c)])
    return flatten(root)


@dataclass
class TestRun:
    results: dict[str, tuple[str, str]]  # Class#method -> (PASS | FAIL | SKIP, first line of the problem)
    crash: str | None = None

    @property
    def problems(self) -> list[str]:
        return [f"{t}: {why}" for t, (status, why) in self.results.items() if status == "FAIL"]


def started_tests(on_test):
    """Follows the lines of `am instrument -r`."""
    values = {}

    def line(text: str) -> None:
        if text.startswith("INSTRUMENTATION_STATUS: "):
            key, _, value = text[24:].partition("=")
            values[key] = value
        elif text.startswith("INSTRUMENTATION_STATUS_CODE: "):
            if text[29:].strip() == "1" and values.get("current", "").isdigit() and values.get("numtests", "").isdigit():
                on_test(int(values["current"]) - 1, int(values["numtests"]), f"{values.get('class', '').rpartition('.')[2]}.{values.get('test', '')}")
            values.clear()
    return line


def parse_instrumentation(text: str) -> TestRun:
    results, values, key = {}, {}, None
    for line in text.splitlines():
        if line.startswith("INSTRUMENTATION_STATUS: "):
            key, _, value = line[24:].partition("=")
            values[key] = value
        elif line.startswith("INSTRUMENTATION_STATUS_CODE: "):
            code = int(line[29:])
            if code != 1 and "class" in values and "test" in values:
                status = "PASS" if code == 0 else "SKIP" if code in (-3, -4) else "FAIL"
                results[f"{values['class']}#{values['test']}"] = (status, values.get("stack", "").split("\n")[0][:500])
            values, key = {}, None
        elif line.startswith("INSTRUMENTATION_"):
            key = None
        elif key:
            values[key] += "\n" + line
    crash = None
    if "INSTRUMENTATION_CODE: -1" not in text:  # the test runner itself always ends with -1
        m = re.search(r"longMsg=(.+)", text) or re.search(r"shortMsg=(.+)", text) or re.search(r"INSTRUMENTATION_FAILED: (.+)", text)
        crash = m[1].strip() if m else text.strip()[-300:] or "không có kết quả"
    return TestRun(results, crash)
