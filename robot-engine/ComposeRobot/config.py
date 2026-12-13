"""Reads the runner settings from atr.yml, so ATR and the Robot engine share one config file."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class Config:
    name: str = "Compose UI tests"
    serial: str | None = None
    app_apk: Path | None = None
    test_apk: Path | None = None
    install: bool = True
    instrumentation: str | None = None  # "testPackage/runner"; None = auto-detect
    app_package: str | None = None
    instrumentation_args: dict = field(default_factory=dict)
    tags: dict = field(default_factory=dict)  # alias -> annotation FQN
    retries: int = 0
    timeout_seconds: int = 300
    video: str = "always"  # always | on-failure | never
    logcat: bool = True
    pull_paths: list = field(default_factory=list)
    scrcpy_path: str = "scrcpy"
    scrcpy_args: list = field(default_factory=lambda: ["--video-codec=h264", "--max-fps=15", "--video-bit-rate=2M"])

    def annotation_for(self, tag: str) -> str:
        for alias, fqn in self.tags.items():
            if alias.lower() == tag.lower():
                return fqn
        if "." in tag:
            return tag
        raise ValueError(f"Unknown tag '{tag}'. Define it under 'tags:' in the config or use the annotation's full class name.")

    @staticmethod
    def load(path: str | os.PathLike | None = None) -> "Config":
        file = Path(path or "atr.yml")
        if not file.is_file():
            raise FileNotFoundError(f"Config file not found: {file.resolve()}")
        base = file.resolve().parent
        root = yaml.safe_load(file.read_text(encoding="utf-8")) or {}

        def section(name):
            return root.get(name) or {}

        def path_of(value):
            if not value:
                return None
            p = Path(str(value))
            return p if p.is_absolute() else (base / p)

        def video_mode(value):
            v = str(value).strip().lower().replace("_", "-")
            if v in ("always", "on", "true"):
                return "always"
            if v in ("on-failure", "onfailure", "failure"):
                return "on-failure"
            if v in ("never", "off", "false"):
                return "never"
            raise ValueError(f"Invalid video mode '{value}' (use always | on-failure | never)")

        device, apks, execution = section("device"), section("apks"), section("execution")
        artifacts, scrcpy = section("artifacts"), section("scrcpy")
        d = Config()
        instrumentation = root.get("instrumentation")
        if instrumentation is not None and str(instrumentation).lower() == "auto":
            instrumentation = None
        return Config(
            name=str(root.get("name", d.name)),
            # ANDROID_SERIAL wins, so the same config works on the Pi and on an emulator
            serial=os.environ.get("ANDROID_SERIAL") or (str(device["serial"]) if device.get("serial") else None),
            app_apk=path_of(apks.get("app")),
            test_apk=path_of(apks.get("test")),
            install=bool(root.get("install", True)),
            instrumentation=str(instrumentation) if instrumentation else None,
            app_package=str(root["appPackage"]) if root.get("appPackage") else None,
            instrumentation_args={str(k): str(v) for k, v in (root.get("instrumentationArgs") or {}).items()},
            tags={str(k): str(v) for k, v in (root.get("tags") or {}).items()},
            retries=int(execution.get("retries", d.retries)),
            timeout_seconds=int(execution.get("timeoutSeconds", d.timeout_seconds)),
            video=video_mode(artifacts.get("video", d.video)),
            logcat=bool(artifacts.get("logcat", True)),
            pull_paths=[str(p) for p in artifacts.get("pullPaths") or []],
            scrcpy_path=str(scrcpy.get("path", d.scrcpy_path)),
            scrcpy_args=[str(a) for a in scrcpy.get("args") or d.scrcpy_args],
        )
