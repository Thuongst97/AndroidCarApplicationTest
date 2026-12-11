"""Thin adb wrapper: device selection, install, instrumentation, logcat, screen recording."""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass
class ExecResult:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out

    @property
    def output(self) -> str:
        return self.stdout + self.stderr


@dataclass(frozen=True)
class Instrumentation:
    test_package: str
    runner: str
    target_package: str

    @property
    def component(self) -> str:
        return f"{self.test_package}/{self.runner}"


def locate_adb() -> str | None:
    found = shutil.which("adb")
    if found:
        return found
    for var in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        home = os.environ.get(var)
        if home:
            exe = Path(home) / "platform-tools" / ("adb.exe" if os.name == "nt" else "adb")
            if exe.is_file():
                return str(exe)
    return None


def run(cmd, timeout=None) -> ExecResult:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        return ExecResult(p.returncode, p.stdout, p.stderr)
    except subprocess.TimeoutExpired as e:
        def text(b):
            return b.decode("utf-8", "replace") if isinstance(b, bytes) else (b or "")
        return ExecResult(-1, text(e.stdout), text(e.stderr), timed_out=True)


def connected_devices(adb: str) -> list:
    r = run([adb, "devices"], timeout=30)
    devices = []
    for line in r.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            devices.append(parts[0])
    return devices


class Adb:
    def __init__(self, executable: str, serial: str):
        self.executable = executable
        self.serial = serial

    def exec(self, args, timeout=60) -> ExecResult:
        return run([self.executable, "-s", self.serial, *args], timeout=timeout)

    def shell(self, command: str, timeout=60) -> ExecResult:
        return self.exec(["shell", command], timeout=timeout)

    def prop(self, name: str) -> str:
        return self.shell(f"getprop {name}", 15).stdout.strip()

    def device_info(self) -> dict:
        return {
            "serial": self.serial,
            "manufacturer": self.prop("ro.product.manufacturer"),
            "model": self.prop("ro.product.model"),
            "release": self.prop("ro.build.version.release"),
            "sdk": self.prop("ro.build.version.sdk"),
        }

    def install(self, apk: Path) -> ExecResult:
        return self.exec(["install", "-r", "-t", "-g", str(apk)], timeout=300)

    def instrumentations(self) -> list:
        """Parses `pm list instrumentation`: 'instrumentation:pkg/runner (target=app)'."""
        items = []
        for line in self.shell("pm list instrumentation", 30).stdout.splitlines():
            line = line.strip()
            if not line.startswith("instrumentation:"):
                continue
            body = line[len("instrumentation:"):]
            component, _, rest = body.partition(" ")
            target = rest.strip().removeprefix("(target=").removesuffix(")")
            pkg, _, runner = component.partition("/")
            if runner.startswith("."):
                runner = pkg + runner
            items.append(Instrumentation(pkg, runner, target))
        return items

    def force_stop(self, package: str):
        self.shell(f"am force-stop {package}", 15)

    def clear_logcat(self):
        self.exec(["logcat", "-c"], timeout=15)

    def dump_logcat(self) -> str:
        return self.exec(["logcat", "-d", "-v", "threadtime"], timeout=60).stdout

    def pull(self, remote: str, local: Path) -> ExecResult:
        local.mkdir(parents=True, exist_ok=True)
        return self.exec(["pull", remote, str(local)], timeout=120)


class ScreenRecorder:
    """Records a test. Uses scrcpy (host side) when installed, else `adb shell screenrecord`
    (device side, 3-minute limit, works on emulators)."""

    DEVICE_FILE = "/sdcard/compose-robot-video.mp4"

    def __init__(self, adb: Adb, scrcpy_path: str | None, scrcpy_args: list):
        self.adb = adb
        self.scrcpy = shutil.which(scrcpy_path) if scrcpy_path else None
        self.scrcpy_args = scrcpy_args
        self._proc = None
        self._target = None

    def start(self, target: Path):
        target.parent.mkdir(parents=True, exist_ok=True)
        self._target = target
        if self.scrcpy:
            env = dict(os.environ, ADB=self.adb.executable)
            cmd = [self.scrcpy, "-s", self.adb.serial, "--no-window", "--no-audio", "--no-control",
                   *self.scrcpy_args, f"--record={target}"]
            self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, text=True)
            deadline = time.time() + 30
            while time.time() < deadline:  # wait until recording really started
                line = self._proc.stdout.readline()
                if not line or "Recording started" in line:
                    break
        else:
            self.adb.shell(f"rm -f {self.DEVICE_FILE}", 15)
            self._proc = subprocess.Popen(
                [self.adb.executable, "-s", self.adb.serial, "shell", "screenrecord", "--bit-rate", "2000000",
                 self.DEVICE_FILE],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(1)

    def stop(self) -> Path | None:
        if self._proc is None:
            return None
        try:
            if self.scrcpy:
                self.adb.shell("pkill -f com.genymobile.scrcpy.Server", 10)
            else:
                self.adb.shell("pkill -INT screenrecord", 10)
            try:
                self._proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self._proc.send_signal(signal.SIGTERM)
                self._proc.wait(timeout=5)
            if not self.scrcpy:
                time.sleep(1)  # let the device finish writing the MP4
                self.adb.exec(["pull", self.DEVICE_FILE, str(self._target)], timeout=120)
                self.adb.shell(f"rm -f {self.DEVICE_FILE}", 15)
        finally:
            self._proc = None
        t = self._target
        return t if t and t.is_file() and t.stat().st_size > 0 else None
