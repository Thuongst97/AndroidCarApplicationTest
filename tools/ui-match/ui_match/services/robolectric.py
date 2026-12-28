"""Draws the screens on this computer with Robolectric instead of on a device: the same generated tests, the same code of
the app and Android's own drawing code, but no device, no emulator and no APK. For quick rounds while someone writes the UI.

It is not the device: the fonts and the settings of the maker are missing, so a screen is only verified on a device."""
from __future__ import annotations

import shutil
from pathlib import Path

from ..store import UserError
from .device import DeviceError, DeviceInfo, TestRun
from .repo import RepoConfig

SERIAL = "robolectric"  # stands where the serial of a device stands
NAME = "Robolectric"
VERSION = "4.18.1"
SDK = 36
SCRIPT = Path(__file__).resolve().parent.parent / "kotlin" / "robolectric.gradle"
ON_DEVICE, HERE = "File(context.getExternalFilesDir(null), UI_MATCH_DIR)", 'File(System.getProperty("ui-match.out")!!)'


class Robolectric:
    """Answers the calls of a run like `Device` does. All `tests` run together at the first call: Gradle and Android need
    several seconds to start, a screen after that less than one."""

    def __init__(self, config: RepoConfig, gradle, size: tuple[int, int, int], tests: list[str]):
        self.config, self._gradle, self.size, self.tests = config, gradle, size, tests
        self.folder = config.module_dir / "build" / "ui-match-robolectric"
        self._results: dict[str, tuple[str, str]] | None = None

    def info(self) -> DeviceInfo:
        width, height, dpi = self.size
        return DeviceInfo(SERIAL, NAME, width, height, dpi, f"{NAME} {VERSION}, SDK {SDK}", [], "")

    def current_user(self) -> str:
        return "0"

    def clear_capture(self, *_) -> None:
        pass  # the folder is empty before every start

    def instrument(self, test_package: str, user: str, timeout: float = 300, on_test=None, **args: str) -> TestRun:
        if self._results is None:
            self._write_sources()
            self._gradle(self.config, f"{self.config.module}:testDebugUnitTest", *(x for t in self.tests for x in ("--tests", t.replace("#", "."))),
                         "--init-script", str(SCRIPT), f"-DuiMatch.module={self.config.module}", f"-DuiMatch.folder={self.folder}",
                         f"-DuiMatch.robolectric={VERSION}", "--no-configuration-cache")
            self._results = self._read_results()
        test = args["class"]
        return TestRun({test: self._results[test]} if test in self._results else {})

    def pull_capture(self, package: str, user: str, screen_id: str) -> tuple[bytes, bytes]:
        files = [self.folder / "captures" / f"{screen_id}.{ext}" for ext in ("png", "json")]
        if missing := next((f for f in files if not f.is_file()), None):
            raise DeviceError(f"Test đã chạy nhưng không có file {missing.name}.")
        return files[0].read_bytes(), files[1].read_bytes()

    def _write_sources(self) -> None:
        """A copy of the generated tests and of what they use. The other tests in that folder may need a device."""
        c, source = self.config, self.config.root / self.config.test_source
        shutil.rmtree(self.folder, ignore_errors=True)
        (self.folder / "captures").mkdir(parents=True)
        used = [q.rpartition(".")[0] for x in c.screens for q in (x.fixture, x.render, x.prepare) if q] + ([c.theme.rpartition(".")[0]] if c.theme else [])
        for package in dict.fromkeys([c.test_package, *used]):
            path = Path(*package.split("."))
            # `com.a.Fixtures.default` names an object, so its file is one level higher.
            path = path if (source / path).is_dir() else path.parent
            if (source / path).is_dir():
                shutil.copytree(source / path, self.folder / "src" / path, dirs_exist_ok=True, ignore=lambda d, names: [n for n in names if (Path(d) / n).is_dir()])
        capture = self.folder / "src" / Path(*c.test_package.split(".")) / "UiMatchCapture.kt"
        text = capture.read_text(encoding="utf-8") if capture.is_file() else ""
        if ON_DEVICE not in text:
            raise UserError("Chưa có file test được sinh, hoặc file đã cũ. Chạy ui-match gen trước.")
        capture.write_text(text.replace(ON_DEVICE, HERE), encoding="utf-8")
        width, height, dpi = self.size
        w, h = round(width * 160 / dpi), round(height * 160 / dpi)
        settings = self.folder / "resources" / Path(*c.test_package.split(".")) / "robolectric.properties"
        settings.parent.mkdir(parents=True)
        settings.write_text(f"sdk={SDK}\nqualifiers=w{w}dp-h{h}dp-{'land' if w > h else 'port'}-{'night' if c.night else 'notnight'}-{dpi}dpi\n", encoding="utf-8")

    def _read_results(self) -> dict[str, tuple[str, str]]:
        """One line per test, written by robolectric.gradle."""
        file = self.folder / "results.txt"
        rows = [line.split("\t") for line in file.read_text(encoding="utf-8").splitlines()] if file.is_file() else []
        states = {"SUCCESS": "PASS", "FAILURE": "FAIL", "SKIPPED": "SKIP"}
        return {test: (states[state], why[:500]) for test, state, why in rows}
