"""The files in the app's repository: ui-match/screens.yaml (written by people), the lock file,
the specs and approvals.json (all written by this tool)."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from ..store import SCREEN_ID, UserError, text_of
from . import region

QUALIFIED = re.compile(r"[a-z]\w*(\.[A-Za-z_]\w*)+")
COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
METHOD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
LOCALE = re.compile(r"[a-z]{2,3}(-[A-Za-z0-9]{2,8})*")
MODULE = re.compile(r"(:[\w-]+)+")


@dataclass
class ScreenSpec:
    id: str
    figma_node: str
    composable: str
    fixture: str | None = None
    # For screens that cannot be shown by `Composable(fixture)`: a @Composable function of the test
    # sources that shows it, and an extension of ComposeContentTestRule that runs before the capture.
    render: str | None = None
    prepare: str | None = None
    # The frame is one part of the UI, such as a button or a popup, and not a whole screen.
    component: bool = False
    background: str = "#FFFFFF"  # behind a component, on both sides

    @property
    def name(self) -> str:
        return self.composable.rsplit(".", 1)[1]

    @property
    def package(self) -> str:
        return self.composable.rsplit(".", 1)[0]

    @property
    def group(self) -> str:
        """ClimateScreen -> Climate: names ClimateTags and ClimateFigmaTest."""
        return self.name.removesuffix("Screen") or self.name


@dataclass
class RepoConfig:
    root: Path
    project: str
    figma_file: str
    frame_unit: str
    module: str
    package: str
    main_source: str
    test_source: str
    test_package: str
    theme: str | None
    # What a capture must not take from the device. None leaves it as the device has it.
    locale: str | None = None
    font_scale: float | None = None
    night: bool | None = None
    unit_tests: list[str] = field(default_factory=list)
    screens: list[ScreenSpec] = field(default_factory=list)

    @property
    def dir(self) -> Path:
        return self.root / "ui-match"

    @property
    def module_dir(self) -> Path:
        return self.root.joinpath(*self.module.strip(":").split(":"))

    @property
    def lock_path(self) -> Path:
        return self.dir / "ui-match.lock.json"

    @property
    def approvals_path(self) -> Path:
        return self.dir / "approvals.json"

    def spec_path(self, screen_id: str, ext: str = "json") -> Path:
        return self.dir / "specs" / f"{screen_id}.{ext}"

    def screen(self, screen_id: str) -> ScreenSpec | None:
        return next((x for x in self.screens if x.id == screen_id), None)

    def test_class(self, screen: ScreenSpec) -> str:
        return f"{self.test_package}.{screen.group}FigmaTest"

    def read_lock(self) -> dict:
        if not self.lock_path.is_file():
            return {"schema_version": 1, "screens": {}}
        return json.loads(self.lock_path.read_text(encoding="utf-8"))

    def write_lock(self, lock: dict) -> str:
        write_if_changed(self.lock_path, text_of(lock))
        return self.lock_hash()

    def lock_hash(self) -> str | None:
        return file_hash(self.lock_path)


def file_hash(path: Path) -> str | None:
    """Line endings do not count: a Windows checkout gives the same hash."""
    if not path.is_file():
        return None
    return "sha256:" + hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def write_if_changed(path: Path, text: str) -> bool:
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return True


SETTINGS = ("settings.gradle.kts", "settings.gradle")


def find_repo(start: Path) -> Path | None:
    return next((p for p in (start, *start.parents) if (p / "ui-match" / "screens.yaml").is_file()), None)


def load_config(root: Path) -> RepoConfig:
    path = root / "ui-match" / "screens.yaml"
    if not path.is_file():
        raise UserError(f"Không có tệp {path}.")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise UserError(f"screens.yaml sai cú pháp: {e}") from None

    def need(source, key: str, pattern: re.Pattern | None = None, optional=False, where=""):
        value = source.get(key) if isinstance(source, dict) else None
        if value is None and optional:
            return None
        if not isinstance(value, str) or (pattern and not pattern.fullmatch(value)):
            raise UserError(f"screens.yaml: {where}{key} bị thiếu hoặc không hợp lệ ({value!r}).")
        return value

    def folder(key: str, default: str) -> str:
        value = need(android, key, optional=True, where="android.") or default
        if not (root / value).resolve().is_relative_to(root.resolve()):
            raise UserError(f"screens.yaml: android.{key} phải nằm trong kho mã.")
        return value

    android = data.get("android") if isinstance(data, dict) else None
    module = need(android, "module", MODULE, where="android.")
    module_path = module.strip(":").replace(":", "/")
    package = need(android, "package", QUALIFIED, where="android.")
    unit = need(data, "frame_unit", re.compile("dp|px"))
    screens = []
    for i, x in enumerate(data.get("screens") or []):
        where = f"screens[{i}]."
        sid = need(x, "id", METHOD, where=where)
        if any(s.id == sid for s in screens) or not SCREEN_ID.fullmatch(sid):
            raise UserError(f"screens.yaml: id “{sid}” bị trùng hoặc quá dài.")
        component = x.get("component", False)
        if not isinstance(component, bool):
            raise UserError(f"screens.yaml: {where}component phải là true hoặc false.")
        screens.append(ScreenSpec(sid, need(x, "figma_node", re.compile(rf"[\w:;-]+({region.SUFFIX})?"), where=where).replace("-", ":"),
                                  need(x, "composable", QUALIFIED, where=where),
                                  *(need(x, k, QUALIFIED, optional=True, where=where) for k in ("fixture", "render", "prepare")),
                                  component, need(x, "background", COLOR, optional=True, where=where) or ("#000000" if android.get("night") is True else "#FFFFFF")))
    tasks = android.get("unit_tests") or []
    if not isinstance(tasks, list) or not all(isinstance(t, str) and MODULE.fullmatch(t) for t in tasks):
        raise UserError("screens.yaml: android.unit_tests phải là danh sách task Gradle, ví dụ [\":app:testDebugUnitTest\"].")
    scale, night = android.get("font_scale"), android.get("night")
    if scale is not None and (isinstance(scale, bool) or not isinstance(scale, (int, float)) or not 0.5 <= scale <= 3):
        raise UserError("screens.yaml: android.font_scale phải là số từ 0.5 đến 3.")
    if not isinstance(night, (bool, type(None))):
        raise UserError("screens.yaml: android.night phải là true hoặc false.")
    return RepoConfig(root.resolve(), need(data, "project"), need(data, "figma_file", re.compile(r"\w+")), unit, module, package,
                      folder("main_source", f"{module_path}/src/main/java"), folder("test_source", f"{module_path}/src/androidTest/java"),
                      need(android, "test_package", QUALIFIED, optional=True, where="android.") or f"{package}.uimatch",
                      need(android, "theme", QUALIFIED, optional=True, where="android."),
                      need(android, "locale", LOCALE, optional=True, where="android."), scale, night, tasks, screens)
