"""Robot Framework parser for `*.compose` files: turns the test APK into Robot suites and tests.

A `.compose` file is a small YAML file::

    config: ../atr.yml      # runner settings (APKs, device, tags, retries, video)
    name: Compose UI        # optional suite name (default: file name)

When Robot parses it, the parser installs the APKs, lists the tests in the test APK and builds one
child suite per test class and one Robot test per test method. Tag aliases from the config become
Robot tags, so `robot --include Smoke` and `--test "*mute*"` select Compose tests as usual.
"""
from __future__ import annotations

from itertools import groupby
from pathlib import Path

import yaml
from robot.api import TestSuite
from robot.errors import DataError

from .config import Config
from .session import EngineError, Session

LIBRARY = "ComposeRobot"


class ComposeParser:
    EXTENSION = "compose"

    def parse(self, source: Path, defaults) -> TestSuite:
        spec = yaml.safe_load(Path(source).read_text(encoding="utf-8")) or {}
        config_path = (Path(source).parent / spec.get("config", "atr.yml")).resolve()
        try:
            config = Config.load(config_path)
            session = Session(config).prepare()
            tests = session.discover()
            tags = session.tags_by_test()
        except (EngineError, FileNotFoundError, ValueError) as e:
            raise DataError(f"Cannot build Compose suite: {e}") from None

        d = session.device
        suite = TestSuite(name=spec.get("name") or TestSuite.name_from_source(source), source=source,
                          doc=f"Compose UI tests from `{config.test_apk.name if config.test_apk else 'the test APK'}`, "
                              f"run with `{session.instrumentation.component}`.")
        suite.metadata["Device"] = f"{d['manufacturer']} {d['model']}, Android {d['release']} ({d['serial']})"
        suite.metadata["Config"] = str(config_path)

        # The suite file installed the APKs; the library must not reinstall per test.
        lib_args = (str(config_path), "install=False")
        for class_name, methods in groupby(sorted(tests), key=lambda t: t.class_name):
            child = suite.suites.create(name=class_name.rsplit(".", 1)[-1], doc=f"`{class_name}`")
            child.resource.imports.library(LIBRARY, args=lib_args)
            for t in methods:
                tc = child.tests.create(name=t.method, tags=["compose", *tags.get(t, []), *defaults.tags],
                                        timeout=defaults.timeout)
                tc.body.create_keyword(name=f"{LIBRARY}.Run Compose Test", args=[t.full_name])
        return suite

    def parse_init(self, source: Path, defaults) -> TestSuite:
        raise NotImplementedError
