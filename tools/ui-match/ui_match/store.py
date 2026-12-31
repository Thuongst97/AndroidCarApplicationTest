"""The database and the files next to it. The CLI and the web app share both."""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine, select

from .models import Capture, Design, Project, Screen
from .services.compare_spec import DEFAULT_THRESHOLDS

SCREEN_ID = re.compile(r"[A-Za-z0-9_-]{1,80}")
PROJECT_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,60}")
MAX_UPLOAD = 20 * 1024 * 1024
MAX_PIXELS = 50_000_000


class UserError(ValueError):
    """A problem the user can fix; the message says how."""


def default_data_dir() -> Path:
    if chosen := os.environ.get("UI_MATCH_DATA"):
        return Path(chosen)
    source = Path(__file__).resolve().parent.parent
    # An installed package must not keep data next to its code: an update would delete it.
    return source / "data" if (source / "pyproject.toml").is_file() else Path.home() / ".ui-match"


class Store:
    def __init__(self, data_dir: Path | str | None = None):
        self.dir = Path(data_dir or default_data_dir()).resolve()
        for sub in ("designs", "captures", "runs", "overviews"):
            (self.dir / sub).mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(f"sqlite:///{self.dir / 'ui-match.db'}", connect_args={"timeout": 30, "check_same_thread": False},
                                    pool_size=20, max_overflow=-1)  # a page holds up to two: with a limit, many clients would wait for each other

        @event.listens_for(self.engine, "connect")
        def pragmas(connection, _):
            connection.execute("PRAGMA journal_mode=WAL")  # the web app reads while a run writes
            connection.execute("PRAGMA foreign_keys=ON")

        SQLModel.metadata.create_all(self.engine)
        with self.engine.begin() as c:  # a database of an older version
            known = {row[1] for row in c.exec_driver_sql("PRAGMA table_info(run)")}
            for name, kind in (("batch", "INTEGER"), ("tests_done", "INTEGER"), ("tests_total", "INTEGER"), ("test_now", "VARCHAR")):
                if name not in known:
                    c.exec_driver_sql(f"ALTER TABLE run ADD COLUMN {name} {kind}")
            if "device" not in {row[1] for row in c.exec_driver_sql("PRAGMA table_info(project)")}:
                c.exec_driver_sql("ALTER TABLE project ADD COLUMN device VARCHAR")
            if "evidence" not in known:
                c.exec_driver_sql("ALTER TABLE run ADD COLUMN evidence JSON DEFAULT '{}'")
            if "auto" not in {row[1] for row in c.exec_driver_sql("PRAGMA table_info(chat)")}:
                c.exec_driver_sql("ALTER TABLE chat ADD COLUMN auto BOOLEAN DEFAULT 0")

    @property
    def encoders_file(self) -> Path:
        return self.dir / "encoders.json"

    def encoders(self) -> dict[str, int]:
        """Which video encoder works on which device, so that only the first live screen has to try."""
        try:
            return {str(k): int(v) for k, v in json.loads(self.encoders_file.read_text(encoding="utf-8")).items()}
        except (OSError, ValueError, AttributeError, TypeError):
            return {}

    def session(self) -> Session:
        return Session(self.engine, expire_on_commit=False)

    # Files -----------------------------------------------------------------------------------------

    def design_file(self, design_id: int, ext: str = "png") -> Path:
        return self.dir / "designs" / f"{design_id}.{ext}"

    def overview_file(self, file_key: str, node: str) -> Path:
        return self.dir / "overviews" / f"{file_key}_{re.sub(r'[^A-Za-z0-9]', '-', node)}.png"

    def overviews(self, file_key: str) -> list[Path]:
        return list((self.dir / "overviews").glob(f"{file_key}_*.png"))

    def capture_file(self, capture_id: int, ext: str = "png") -> Path:
        return self.dir / "captures" / f"{capture_id}.{ext}"

    def run_file(self, run_id: int, run_screen_id: int, what: str) -> Path:
        folder = self.dir / "runs" / str(run_id)
        folder.mkdir(exist_ok=True)
        return folder / f"{run_screen_id}-{what}.png"


# ---- Checks on incoming data --------------------------------------------------------------------------

def check_png(data: bytes) -> tuple[int, int]:
    if len(data) > MAX_UPLOAD:
        raise UserError("Ảnh lớn hơn 20 MB. Export lại ở tỷ lệ nhỏ hơn.")
    try:
        with Image.open(io.BytesIO(data), formats=["PNG"]) as im:
            size = im.size
            if size[0] * size[1] > MAX_PIXELS:
                raise UserError("Ảnh có quá nhiều điểm ảnh. Export lại ở tỷ lệ nhỏ hơn.")
            im.load()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise UserError("File này không phải ảnh PNG hợp lệ. Export lại từ Figma với định dạng PNG.") from None
    return size


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _check_elements(data: dict, what: str) -> None:
    seen = set()
    for i, e in enumerate(data.get("elements", ())):
        b = e.get("bounds_dp") if isinstance(e, dict) else None
        if not isinstance(b, dict) or not all(_number(b.get(k)) for k in "xywh") or not isinstance(e.get("id"), str):
            raise UserError(f"{what}: thành phần thứ {i + 1} thiếu id hoặc bounds_dp.")
        if e["id"] in seen:
            raise UserError(f"{what}: id “{e['id']}” bị trùng.")
        seen.add(e["id"])
        e.setdefault("text", None)
        e.setdefault("text_style", None)
        color = (e["text_style"] or {}).get("color")
        if color is not None and not re.fullmatch(r"#([0-9A-Fa-f]{2})?[0-9A-Fa-f]{6}", str(color)):
            raise UserError(f"{what}: màu “{color}” của “{e['id']}” không đúng dạng #RRGGBB.")


def _parse(raw: bytes | str, what: str) -> dict:
    try:
        data = json.loads(raw)
    except ValueError:
        raise UserError(f"{what} không phải JSON hợp lệ.") from None
    if not isinstance(data, dict) or data.get("schema_version") != 1 or not isinstance(data.get("elements"), list):
        raise UserError(f"{what} không đúng định dạng (cần schema_version 1 và danh sách elements).")
    _check_elements(data, what)
    return data


def parse_spec(raw: bytes | str) -> dict:
    data = _parse(raw, "Spec JSON")
    frame = data.get("frame")
    if not isinstance(frame, dict) or frame.get("unit") not in ("dp", "px") or not all(_number(frame.get(k)) and frame[k] > 0 for k in "wh"):
        raise UserError("Spec JSON thiếu frame (w, h, unit).")
    return data


def parse_capture(raw: bytes | str, screen: str) -> dict:
    data = _parse(raw, "Capture JSON")
    display = data.get("display")
    if not isinstance(display, dict) or not all(_number(display.get(k)) and display[k] > 0 for k in ("width_px", "height_px", "density_dpi")):
        raise UserError("Capture JSON thiếu display (width_px, height_px, density_dpi).")
    if data.get("screen_id") != screen:
        raise UserError(f"Capture JSON là của screen “{data.get('screen_id')}”, không phải “{screen}”.")
    return data


def spec_hash(spec: dict) -> str:
    """Of the design itself: syncing again without a change gives the same hash."""
    stable = {**spec, "figma": {k: v for k, v in (spec.get("figma") or {}).items() if k != "synced_at"}}
    return "sha256:" + hashlib.sha256(json.dumps(stable, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def text_of(data) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


# ---- Rows -----------------------------------------------------------------------------------------------

def project_by_name(s: Session, name: str) -> Project | None:
    return s.exec(select(Project).where(Project.name == name)).first()


def create_project(s: Session, name: str, title: str | None = None, **fields) -> Project:
    if not PROJECT_NAME.fullmatch(name):
        raise UserError("Tên project chỉ gồm chữ thường không dấu, số, gạch ngang và gạch dưới.")
    if project_by_name(s, name):
        raise UserError(f"Đã có project tên “{name}”.")
    project = Project(name=name, title=title or name, thresholds=dict(DEFAULT_THRESHOLDS), **fields)
    s.add(project)
    s.flush()
    from .services.approvals import approve_settings
    approve_settings(project, "mặc định")
    return project


def screens_of(s: Session, project_id: int) -> list[Screen]:
    return list(s.exec(select(Screen).where(Screen.project_id == project_id).order_by(Screen.id)))


def screen_named(s: Session, project_id: int, name: str, create: bool = False) -> Screen:
    found = s.exec(select(Screen).where(Screen.project_id == project_id, Screen.name == name)).first()
    if found:
        return found
    if not create:
        raise UserError(f"Không có screen “{name}” trong project này.")
    if not SCREEN_ID.fullmatch(name):
        raise UserError("Tên screen chỉ gồm chữ không dấu, số, gạch ngang và gạch dưới.")
    screen = Screen(project_id=project_id, name=name)
    s.add(screen)
    s.flush()
    return screen


def latest_design(s: Session, screen_id: int) -> Design | None:
    return s.exec(select(Design).where(Design.screen_id == screen_id).order_by(Design.version.desc())).first()


def latest_capture(s: Session, screen_id: int) -> Capture | None:
    return s.exec(select(Capture).where(Capture.screen_id == screen_id).order_by(Capture.id.desc())).first()


def add_design(store: Store, s: Session, screen: Screen, png: bytes, spec: dict | None, source: str) -> Design:
    check_png(png)
    last = latest_design(s, screen.id)
    design = Design(screen_id=screen.id, version=last.version + 1 if last else 1, source=source,
                    has_spec=spec is not None, spec_hash=spec_hash(spec) if spec else None)
    s.add(design)
    s.flush()
    store.design_file(design.id).write_bytes(png)
    if spec:
        store.design_file(design.id, "json").write_text(text_of(spec), encoding="utf-8")
    return design


def add_capture(store: Store, s: Session, screen: Screen, png: bytes, data: dict, **fields) -> Capture:
    width, height = check_png(png)
    display = data["display"]
    if (width, height) != (display["width_px"], display["height_px"]):
        raise UserError(f"Ảnh chụp là {width}×{height} px nhưng JSON ghi {display['width_px']}×{display['height_px']} px.")
    app = data.get("app") or {}
    capture = Capture(screen_id=screen.id, source=data.get("source") or "uiautomator", elements=len(data["elements"]),
                      app=" ".join(str(v) for v in (app.get("package"), app.get("version")) if v) or None, **display, **fields)
    s.add(capture)
    s.flush()
    store.capture_file(capture.id).write_bytes(png)
    store.capture_file(capture.id, "json").write_text(text_of(data), encoding="utf-8")
    return capture


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def iso(at: datetime | None = None) -> str:
    return (at or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
