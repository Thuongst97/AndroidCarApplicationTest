"""Robot Framework keyword library that runs Compose UI tests (instrumented tests) on a device."""
from __future__ import annotations

import html
import os
from pathlib import Path

from robot.api import SkipExecution, logger
from robot.libraries.BuiltIn import BuiltIn

from . import instrumentation as ins
from .config import Config
from .session import EngineError, Session, folder_name


class ComposeRobot:
    """Runs Jetpack Compose UI tests from the androidTest APK as Robot Framework tests.

    Every `Run Compose Test` call runs one test method with `am instrument` and logs its evidence
    (screenshots, video, logcat, instrumentation output) into Robot's log.html.

    Settings come from the same `atr.yml` that ATR uses. `ANDROID_SERIAL` overrides `device.serial`,
    so one config works on the head unit and on an emulator.
    """

    ROBOT_LIBRARY_SCOPE = "GLOBAL"
    ROBOT_LIBRARY_DOC_FORMAT = "reST"

    def __init__(self, config: str = "atr.yml", install: bool = True):
        self._config_path = config
        self._install = install
        self._session: Session | None = None
        self._count = 0

    # ---------------------------------------------------------------- keywords
    def prepare_compose_device(self, install: bool | None = None):
        """Connects to the device, installs the APKs (unless ``install=False``) and finds the runner.

        Called automatically by `Run Compose Test`; call it in a suite setup to fail early.
        """
        cfg = Config.load(self._config_path)
        self._session = Session(cfg).prepare(self._install if install is None else install)
        d = self._session.device
        logger.info(f"Device {d['serial']}: {d['manufacturer']} {d['model']}, Android {d['release']} (SDK {d['sdk']}). "
                    f"Runner {self._session.instrumentation.component}")

    def list_compose_tests(self, annotation: str | None = None) -> list:
        """Returns the test ids (``pkg.Class#method``) in the test APK, optionally only those with
        ``annotation`` (a tag alias from the config, such as ``Smoke``, or a full annotation name)."""
        session = self._ensure_session()
        fqn = session.config.annotation_for(annotation) if annotation else None
        return [t.full_name for t in session.discover(fqn)]

    def run_compose_test(self, test: str, retries: int | None = None):
        """Runs one Compose test, ``pkg.Class#method``, and fails with its assertion message.

        Retries come from ``execution.retries`` in the config unless given. A test that passes on a
        retry passes and gets the tag ``flaky``. ``@Ignore`` and failed assumptions become SKIP.
        """
        session = self._ensure_session()
        test_id = ins.TestId.parse(test)
        retries = session.config.retries if retries is None else int(retries)
        self._count += 1
        root = self._output_dir() / "compose-artifacts" / folder_name(self._count, test_id)

        attempts = []
        for n in range(1, retries + 2):
            attempt = session.run_attempt(test_id, root / f"a{n}", n)
            attempts.append(attempt)
            self._log_attempt(attempt, n, retries + 1)
            if attempt.status in (ins.PASS, ins.SKIP):
                break

        final = attempts[-1]
        if final.status == ins.PASS:
            if len(attempts) > 1:
                BuiltIn().set_tags("flaky")
                logger.warn(f"{test_id.full_name} is flaky: passed on attempt {len(attempts)}.")
            return
        if final.status == ins.SKIP:
            raise SkipExecution(final.message or "Test was ignored")
        prefix = "" if final.status == ins.FAIL else "ERROR: "
        raise AssertionError(prefix + (final.message or "Test failed"))

    # ----------------------------------------------------------------- helpers
    def _ensure_session(self) -> Session:
        if self._session is None:
            try:
                self.prepare_compose_device()
            except EngineError as e:
                raise AssertionError(str(e)) from None
        return self._session

    @staticmethod
    def _output_dir() -> Path:
        try:
            return Path(BuiltIn().get_variable_value("${OUTPUT DIR}"))
        except Exception:  # used outside a Robot run
            return Path.cwd()

    def _rel(self, path: Path) -> str:
        return Path(os.path.relpath(path, self._output_dir())).as_posix()

    def _log_attempt(self, a, n: int, total: int):
        color = {"PASS": "#2e7d32", "SKIP": "#b38600"}.get(a.status, "#c62828")
        parts = [f'<b>Attempt {n}/{total}: <span style="color:{color}">{a.status}</span></b> '
                 f"({a.duration_s:.1f} s)"]
        if a.message:
            parts.append(f"<br><code>{html.escape(a.message)}</code>")
        links = [(p, p.name) for p in (a.logcat, a.instrumentation_log) if p] + [(f, f.name) for f in a.files]
        if links:
            parts.append("<br>" + " | ".join(f'<a href="{html.escape(self._rel(p))}">{html.escape(t)}</a>' for p, t in links))
        if a.video:
            src = html.escape(self._rel(a.video))
            parts.append(f'<br><video controls width="480" src="{src}"></video><br><a href="{src}">video.mp4</a>')
        for img in a.screenshots:
            src = html.escape(self._rel(img))
            parts.append(f'<br><a href="{src}"><img src="{src}" width="400" title="{html.escape(img.name)}"></a>')
        logger.info("".join(parts), html=True)
        if a.stack_trace:
            logger.debug(a.stack_trace)
