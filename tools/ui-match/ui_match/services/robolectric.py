"""Draws the screens on this computer with Robolectric instead of on a device: the same generated tests, the same code of
the app and Android's own drawing code, but no device, no emulator and no APK. The usual way to run, with the behaviour tests of the screens.

It is not the device: the fonts and the settings of the maker are missing, so a screen is only verified on a device."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from ..store import UserError
from .device import DeviceError, DeviceInfo, TestRun
from .repo import RepoConfig

NO_TEST = "không tìm thấy kiểm thử này trong src/androidTest hoặc src/test"
SERIAL = "robolectric"  # stands where the serial of a device stands
NAME = "Robolectric"
VERSION = "4.18.1"
SDK = 36  # robolectric.gradle takes 35 when the tests run on a Java older than 21
SCRIPT = Path(__file__).resolve().parent.parent / "kotlin" / "robolectric.gradle"
IMPORT = re.compile(r"^import\s+(?:static\s+)?([\w.]+)", re.M)
ON_DEVICE, HERE = "File(context.getExternalFilesDir(null), UI_MATCH_DIR)", 'File(System.getProperty("ui-match.out")!!)'


class Robolectric:
    """Answers the calls of a run like `Device` does. All `tests` run together at the first call: Gradle and Android need
    several seconds to start, a screen after that less than one. `behaviour`: tests of the app itself that run with them."""

    def __init__(self, config: RepoConfig, gradle, size: tuple[int, int, int], tests: list[str], behaviour: list[str] = ()):
        self.config, self._gradle, self.size, self.tests, self.behaviour = config, gradle, size, tests, list(dict.fromkeys(behaviour))
        self.folder = config.module_dir / "build" / "ui-match-robolectric"
        self._results: dict[str, tuple[str, str]] | None = None
        self.failed: UserError | None = None  # the build is the same for every screen, so it is tried once

    def info(self) -> DeviceInfo:
        width, height, dpi = self.size
        return DeviceInfo(SERIAL, NAME, width, height, dpi, f"{NAME} {VERSION}, SDK {SDK}", [], "")

    def current_user(self) -> str:
        return "0"

    def clear_capture(self, *_) -> None:
        pass  # the folder is empty before every start

    def instrument(self, test_package: str, user: str, timeout: float = 300, on_test=None, **args: str) -> TestRun:
        if self.failed:
            raise self.failed
        if self._results is None:
            try:
                self._start()
            except UserError as e:
                self.failed = e
                raise
        test = args["class"]
        return TestRun({test: self._results[test]} if test in self._results else {})

    def _start(self) -> None:
        self._write_sources()
        self._gradle(self.config, f"{self.config.module}:testDebugUnitTest",
                     *(x for t in [*self.tests, *self.behaviour] for x in ("--tests", t.replace("#", "."))),
                     "--init-script", str(SCRIPT), f"-DuiMatch.module={self.config.module}", f"-DuiMatch.folder={self.folder}",
                     f"-DuiMatch.robolectric={VERSION}", "--no-configuration-cache")
        self._results = self._read_results()

    def behaviour_results(self) -> dict[str, str | None]:
        """Each behaviour test, and why it did not pass."""
        def why(test: str) -> str | None:
            state, text = (self._results or {}).get(test, ("", NO_TEST))
            return None if state == "PASS" else text or ("kiểm thử bị bỏ qua" if state == "SKIP" else "kiểm thử bị lỗi")
        return {t: why(t) for t in self.behaviour}

    def pull_capture(self, package: str, user: str, screen_id: str) -> tuple[bytes, bytes]:
        files = [self.folder / "captures" / f"{screen_id}.{ext}" for ext in ("png", "json")]
        if missing := next((f for f in files if not f.is_file()), None):
            raise DeviceError(f"Kiểm thử đã chạy nhưng không có tệp {missing.name}.")
        return files[0].read_bytes(), files[1].read_bytes()

    def _write_sources(self) -> None:
        """A copy of the generated tests, the behaviour tests and what they use. The other tests may need a device."""
        c = self.config
        folders = [p for p in dict.fromkeys([c.root / c.test_source, *(c.module_dir / "src/androidTest" / x for x in ("java", "kotlin"))]) if p.is_dir()]
        shutil.rmtree(self.folder, ignore_errors=True)
        (self.folder / "captures").mkdir(parents=True)
        used = [q.rpartition(".")[0] for x in c.screens for q in (x.fixture, x.render, x.prepare) if q] + ([c.theme.rpartition(".")[0]] if c.theme else [])
        tested = [t.partition("#")[0].rpartition(".")[0] for t in self.behaviour]
        waiting, seen = [c.test_package, *used, *tested], set()
        while waiting:
            package = waiting.pop()
            path = Path(*package.split("."))
            # `com.a.Fixtures.default` names an object, so its file is one level higher.
            path = path if any((f / path).is_dir() for f in folders) else path.parent
            if path in seen or path == Path():
                continue
            seen.add(path)
            for file in (p for f in folders if (f / path).is_dir() for p in sorted((f / path).iterdir()) if p.suffix in (".kt", ".java")):
                (self.folder / "src" / path).mkdir(parents=True, exist_ok=True)
                shutil.copy(file, self.folder / "src" / path / file.name)
                waiting += [x.rpartition(".")[0] for x in IMPORT.findall(file.read_text(encoding="utf-8"))]
        capture = self.folder / "src" / Path(*c.test_package.split(".")) / "UiMatchCapture.kt"
        text = capture.read_text(encoding="utf-8") if capture.is_file() else ""
        if ON_DEVICE not in text:
            raise UserError("Chưa có tệp kiểm thử được sinh, hoặc tệp đã cũ. Chạy ui-match gen trước.")
        capture.write_text(text.replace(ON_DEVICE, HERE), encoding="utf-8")
        width, height, dpi = self.size
        w, h = round(width * 160 / dpi), round(height * 160 / dpi)
        for package in {c.test_package, *tested}:
            settings = self.folder / "resources" / Path(*package.split(".")) / "robolectric.properties"
            settings.parent.mkdir(parents=True, exist_ok=True)
            settings.write_text(f"sdk={SDK}\nqualifiers=w{w}dp-h{h}dp-{'land' if w > h else 'port'}-{'night' if c.night else 'notnight'}-{dpi}dpi\n", encoding="utf-8")

    def _read_results(self) -> dict[str, tuple[str, str]]:
        """One line per test, written by robolectric.gradle."""
        file = self.folder / "results.txt"
        rows = [line.split("\t") for line in file.read_text(encoding="utf-8").splitlines()] if file.is_file() else []
        states = {"SUCCESS": "PASS", "FAILURE": "FAIL", "SKIPPED": "SKIP"}
        return {test: (states[state], why[:500]) for test, state, why in rows}
