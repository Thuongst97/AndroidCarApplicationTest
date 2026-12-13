"""Device session: pick the device, install the APKs, find the instrumentation, list and run tests."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import instrumentation as ins
from .adb import Adb, Instrumentation, ScreenRecorder, connected_devices, locate_adb, run
from .config import Config

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


class EngineError(RuntimeError):
    pass


@dataclass
class Attempt:
    index: int
    status: str
    duration_s: float
    message: str | None
    stack_trace: str | None
    folder: Path
    video: Path | None = None
    logcat: Path | None = None
    instrumentation_log: Path | None = None
    screenshots: list = field(default_factory=list)
    files: list = field(default_factory=list)


class Session:
    def __init__(self, config: Config):
        self.config = config
        self.adb: Adb | None = None
        self.instrumentation: Instrumentation | None = None
        self.device: dict = {}

    # ---------------------------------------------------------------- setup
    def prepare(self, install: bool | None = None) -> "Session":
        exe = locate_adb()
        if not exe:
            raise EngineError("adb not found. Install Android platform-tools and set ANDROID_HOME or PATH.")
        devices = connected_devices(exe)
        serial = self.config.serial
        if serial is None:
            if len(devices) == 1:
                serial = devices[0]
            elif not devices:
                raise EngineError("No device connected (adb devices is empty). Start the emulator or connect the head unit.")
            else:
                raise EngineError(f"Several devices connected: {', '.join(devices)}. Set ANDROID_SERIAL or device.serial.")
        if serial not in devices and ":" in serial:  # wireless device (e.g. the Pi): try to connect
            run([exe, "connect", serial], timeout=30)
            devices = connected_devices(exe)
        if serial not in devices:
            raise EngineError(f"Device '{serial}' is not connected. Check `adb devices`.")
        self.adb = Adb(exe, serial)
        self.device = self.adb.device_info()

        if self.config.install if install is None else install:
            for apk in (self.config.app_apk, self.config.test_apk):
                if apk is None:
                    continue
                if not apk.is_file():
                    raise EngineError(f"APK not found: {apk}. Build it first: gradlew :app:assembleDebug :app:assembleDebugAndroidTest")
                r = self.adb.install(apk)
                if not r.ok or "Success" not in r.stdout:
                    raise EngineError(f"Install failed for {apk.name}:\n{r.output}")
        self.instrumentation = self._resolve_instrumentation()
        return self

    def _resolve_instrumentation(self) -> Instrumentation:
        all_ = self.adb.instrumentations()
        configured = self.config.instrumentation
        if configured:
            for i in all_:
                if i.component == configured:
                    return i
            pkg, _, runner = configured.partition("/")
            return Instrumentation(pkg, runner, self.config.app_package or "")
        candidates = [i for i in all_ if not self.config.app_package or i.target_package == self.config.app_package]
        if len(candidates) == 1:
            return candidates[0]
        if not candidates:
            raise EngineError("No test instrumentation found on the device"
                              + (f" for app '{self.config.app_package}'" if self.config.app_package else "")
                              + ". Install the test APK or set 'instrumentation:'.")
        listing = "\n".join(f"  {i.component} (target={i.target_package})" for i in candidates)
        raise EngineError(f"Several instrumentations found; set 'appPackage:' or 'instrumentation:':\n{listing}")

    # ------------------------------------------------------------- discover
    def discover(self, annotation: str | None = None) -> list:
        """Lists tests without running them (`-e log true`), optionally only those with an annotation."""
        args = ["shell", "am", "instrument", "-r", "-w", "-e", "log", "true"]
        if annotation:
            args += ["-e", "annotation", annotation]
        args.append(self.instrumentation.component)
        r = self.adb.exec(args, timeout=300)
        out = ins.parse(r.stdout)
        if out.failure:
            raise EngineError(f"Test discovery failed: {out.failure}")
        return ins.listed_tests(out)

    def tags_by_test(self) -> dict:
        """Tag aliases from the config (`tags:` alias -> annotation), one discovery per alias."""
        tags: dict = {}
        for alias, annotation in self.config.tags.items():
            for t in self.discover(annotation):
                tags.setdefault(t, []).append(alias)
        return tags

    # ------------------------------------------------------------------ run
    def run_attempt(self, test: ins.TestId, folder: Path, index: int) -> Attempt:
        folder.mkdir(parents=True, exist_ok=True)
        cfg, adb = self.config, self.adb
        for remote in cfg.pull_paths:
            adb.shell(f"rm -rf '{remote}'/*", 15)
        if cfg.logcat:
            adb.clear_logcat()

        recorder = None
        if cfg.video != "never":
            recorder = ScreenRecorder(adb, cfg.scrcpy_path, cfg.scrcpy_args)
            try:
                recorder.start(folder / "video.mp4")
            except Exception:  # video is evidence, never a reason to fail the test
                recorder = None

        args = ["shell", "am", "instrument", "-r", "-w", "-e", "class", test.full_name]
        for k, v in cfg.instrumentation_args.items():
            args += ["-e", k, v]
        args.append(self.instrumentation.component)
        started = time.time()
        r = adb.exec(args, timeout=cfg.timeout_seconds)
        duration = time.time() - started
        if r.timed_out and self.instrumentation.target_package:
            adb.force_stop(self.instrumentation.target_package)
        outcome = ins.outcome_of(test, ins.parse(r.stdout), r.timed_out)
        failed = outcome.status in (ins.FAIL, ins.ERROR)

        video = recorder.stop() if recorder else None
        if video and cfg.video == "on-failure" and not failed:
            video.unlink(missing_ok=True)
            video = None

        log_file = folder / "instrumentation.txt"
        log_file.write_text(r.output, encoding="utf-8")
        logcat = None
        if cfg.logcat:
            logcat = folder / "logcat.txt"
            logcat.write_text(adb.dump_logcat(), encoding="utf-8")

        pulled = []
        for remote in cfg.pull_paths:
            target = folder / "files"
            adb.pull(remote, target)
            pulled += [p for p in target.rglob("*") if p.is_file()]
        images = sorted(p for p in pulled if p.suffix.lower() in IMAGE_EXT)
        others = sorted(p for p in pulled if p.suffix.lower() not in IMAGE_EXT)
        return Attempt(index, outcome.status, duration, outcome.message, outcome.stack_trace, folder,
                       video, logcat, log_file, images, others)


def folder_name(index: int, test: ins.TestId) -> str:
    """Short, readable folder name (Windows adb pull fails on paths over 260 chars)."""
    readable = re.sub(r"[^A-Za-z0-9._-]", "_", f"{test.simple_class_name}-{test.method}")[:32]
    return f"t{index:03d}-{readable}"
