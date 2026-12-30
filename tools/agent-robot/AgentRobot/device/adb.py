"""Controls the device through adb."""
from __future__ import annotations

import io
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

from PIL import Image

PNG_START = b"\x89PNG\r\n\x1a\n"
KEYS = {"back": 4, "home": 3, "enter": 66, "delete": 67, "tab": 61, "menu": 82, "recents": 187,
        "volume_up": 24, "volume_down": 25, "up": 19, "down": 20, "left": 21, "right": 22, "center": 23}


class DeviceError(Exception):
    """The device or adb did not do what was asked."""


def find_adb() -> str:
    """AGENT_ROBOT_ADB is for computers where adb has another name."""
    custom = os.environ.get("AGENT_ROBOT_ADB")
    found = shutil.which(custom or "adb")
    if found:
        return found
    if custom:
        raise DeviceError(f"AGENT_ROBOT_ADB={custom} does not exist")
    for variable in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if os.environ.get(variable):
            path = Path(os.environ[variable]) / "platform-tools" / ("adb.exe" if os.name == "nt" else "adb")
            if path.is_file():
                return str(path)
    raise DeviceError("adb was not found. Put it in PATH or set ANDROID_HOME.")


class AdbDevice:
    """display: number of the display to control. 0 is the main screen.

    screenshot_display: the long display number for `screencap -d`, only needed for another
    display than the main one. `adb shell dumpsys SurfaceFlinger --display-id` lists them.
    """

    def __init__(self, serial: str = "", display: int = 0, screenshot_display: str = ""):
        self.adb = find_adb()
        self.serial = serial or os.environ.get("ANDROID_SERIAL", "") or self._only_device()
        self.display = int(display)
        self.screenshot_display = str(screenshot_display or "")

    def _only_device(self) -> str:
        out = subprocess.run([self.adb, "devices"], capture_output=True, text=True, timeout=30).stdout
        serials = [line.split()[0] for line in out.splitlines()[1:] if line.split()[1:2] == ["device"]]
        if len(serials) == 1:
            return serials[0]
        if not serials:
            raise DeviceError("No device is connected. Check `adb devices`.")
        raise DeviceError(f"Several devices are connected, choose one with serial=: {', '.join(serials)}")

    def run(self, *args: str, timeout: float = 60) -> bytes:
        try:
            p = subprocess.run([self.adb, "-s", self.serial, *args], capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise DeviceError(f"adb {args[0]} did not finish in {timeout:g} s") from None
        if p.returncode != 0:
            message = (p.stderr or p.stdout).decode("utf-8", "replace").strip()
            raise DeviceError(f"adb {' '.join(args)[:200]} failed: {message[:500]}")
        return p.stdout

    def shell(self, command: str, timeout: float = 60) -> str:
        return self.run("shell", command, timeout=timeout).decode("utf-8", "replace")

    def screenshot(self) -> Image.Image:
        display = f" -d {shlex.quote(self.screenshot_display)}" if self.screenshot_display else ""
        raw = self.run("exec-out", f"screencap -p{display}")
        # With several displays, Android prints a warning in front of the picture.
        start = raw.find(PNG_START)
        if start < 0:
            raise DeviceError(f"The device gave no screenshot: {raw[:200].decode('utf-8', 'replace')}")
        try:
            return Image.open(io.BytesIO(raw[start:])).convert("RGB")
        except OSError as e:
            raise DeviceError(f"The screenshot is damaged: {e}") from None

    def _input(self, *args) -> None:
        display = f"-d {self.display} " if self.display else ""
        self.shell(f"input {display}" + " ".join(map(str, args)))

    def tap(self, x: int, y: int) -> None:
        self._input("tap", x, y)

    def swipe(self, x1: int, y1: int, x2: int, y2: int, ms: int = 400) -> None:
        self._input("swipe", x1, y1, x2, y2, ms)

    def long_press(self, x: int, y: int, ms: int = 1000) -> None:
        self.swipe(x, y, x, y, ms)

    def type_text(self, text: str) -> None:
        if not text.isascii():
            raise DeviceError("adb can only type English letters. Install agent-robot[uiautomator2] for other text.")
        for index, line in enumerate(text.split("\n")):
            if index:
                self.key("enter")
            if line:
                self._input("text", shlex.quote(line.replace(" ", "%s")))

    def key(self, name: str) -> None:
        if name not in KEYS:
            raise DeviceError(f'Unknown key "{name}". Known keys: {", ".join(KEYS)}')
        self._input("keyevent", KEYS[name])

    def list_apps(self) -> list[str]:
        out = self.shell("cmd package query-activities --brief -a android.intent.action.MAIN "
                         "-c android.intent.category.LAUNCHER")
        return sorted(set(re.findall(r"^\s*([\w.]+)/[\w.$]+\s*$", out, re.M)))

    def open_app(self, package: str) -> None:
        """package: "com.example.app", or "com.example.app/.MainActivity"."""
        if not re.fullmatch(r"[\w.]+(/[\w.$]+)?", package):
            raise DeviceError(f'"{package}" is not a package name')
        component = package
        if "/" not in package:
            out = self.shell(f"cmd package resolve-activity --brief -c android.intent.category.LAUNCHER {package}")
            component = out.strip().splitlines()[-1].strip() if out.strip() else ""
            if "/" not in component:
                raise DeviceError(f"{package} is not installed or has no launcher screen")
        display = f"--display {self.display} " if self.display else ""
        out = self.shell(f"am start -W {display}-n {shlex.quote(component)}")
        if "Error" in out:
            raise DeviceError(f"{package} did not start: {out.strip()[:300]}")

    def stop_app(self, package: str) -> None:
        if not re.fullmatch(r"[\w.]+", package):
            raise DeviceError(f'"{package}" is not a package name')
        self.shell(f"am force-stop {package}")
