"""Test cases straight from Figma, before the app has any UI: declares the frames in screens.yaml and
adds an empty composable for each new screen, so that the generated tests compile and fail."""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from pathlib import Path

import yaml
from sqlmodel import Session

from ..store import PROJECT_NAME, Store, UserError
from . import figma, pipeline, workflow
from .repo import QUALIFIED, SETTINGS, RepoConfig, find_repo, load_config, write_if_changed

KEYWORDS = set("as break class continue do else false for fun if in interface is null object package return super this throw "
               "true try typealias typeof val var when while".split())
BUILD = ("build.gradle.kts", "build.gradle")


# ---- Names -----------------------------------------------------------------------------------------------

def slug(name: str) -> str:
    """`Điều hòa / Mặc định` -> `dieu_hoa_mac_dinh`."""
    plain = unicodedata.normalize("NFKD", name.lower().replace("đ", "d")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", plain).strip("_")[:80].rstrip("_")


def _unnumbered(name: str) -> str:
    """Designers number their frames to sort them: `05 Climate`."""
    return re.sub(r"^\s*\d+[\s._-]+(?=\S)", "", name)


def screen_id(name: str, used: set[str]) -> str:
    """A name for the screen that is also the name of a Kotlin function."""
    wanted = slug(_unnumbered(name))[:70] or "screen"
    if wanted[0].isdigit() or wanted in KEYWORDS:
        wanted = f"screen_{wanted}"
    found, n = wanted, 2
    while found in used:
        found, n = f"{wanted}_{n}", n + 1
    return found


def composable_name(name: str, component: bool = False) -> str:
    """Frames named `Climate / Default` and `Climate / Off` are two states of ClimateScreen. A component is only `Climate`."""
    words = slug(_unnumbered(name).split("/")[0]).split("_")
    pascal = "".join(w[:1].upper() + w[1:] for w in words).removesuffix("Screen")
    return f"{'Figma' if not pascal or pascal[0].isdigit() else ''}{pascal}{'' if component and pascal else 'Screen'}"


def is_component(frame: dict, frames: list[dict]) -> bool:
    """A button or a popup on its own: a Figma component, or a frame clearly smaller than the screens of the file."""
    screens = [(f["w"], f["h"]) for f in frames if f["type"] == "FRAME"]
    if frame["type"] == "COMPONENT" or not screens:
        return frame["type"] == "COMPONENT"
    w, h = max(screens, key=lambda s: s[0] * s[1])
    return frame["w"] <= w and frame["h"] <= h and frame["w"] * frame["h"] < 0.6 * w * h


# ---- Which frames ----------------------------------------------------------------------------------------

def choose(frames: list[dict], linked: str | None, wanted: list[str], everything: bool) -> tuple[list[dict], list[dict]]:
    """The frames to use and the ones left out. Without a choice: every frame that has the size of a screen,
    which is the size most frames have. Icons and notes on the same page have another one."""
    if linked in {f["page"] for f in frames}:  # Figma puts the page into the link when nothing is selected
        frames, linked = [f for f in frames if f["page"] == linked] if not wanted and not everything else frames, None
    by_node = {f["node_id"]: f for f in frames}
    nodes = [w.replace("-", ":") for w in wanted] or ([linked] if linked and not everything else [])
    if nodes:
        if (missing := [n for n in nodes if n not in by_node]) and not wanted:
            raise UserError("Link Figma này không trỏ tới một màn hình. Chọn cả frame của màn hình trong Figma rồi copy link, "
                            "hoặc xóa phần từ “?node-id” trong link để lấy mọi màn hình.")
        if missing:
            raise UserError(f"“{missing[0]}” không phải frame màn hình trong file này. Dùng --all để lấy mọi màn hình, "
                            "hoặc chọn bằng --frame. Xem danh sách bằng ui-match frames.")
        return [by_node[n] for n in dict.fromkeys(nodes)], []
    screens = [f for f in frames if f["type"] == "FRAME"]
    if not screens:
        raise UserError("File Figma này không có frame nào ở cấp ngoài cùng.")
    sizes = Counter((f["w"], f["h"]) for f in screens)
    size = max(sizes, key=lambda s: (sizes[s], s[0] * s[1]))
    chosen = [f for f in screens if (f["w"], f["h"]) == size]
    return chosen, [f for f in screens if f not in chosen]


# ---- screens.yaml ----------------------------------------------------------------------------------------

def _read(folder: Path, names: tuple[str, ...]) -> str | None:
    return next((p.read_text(encoding="utf-8", errors="replace") for n in names if (p := folder / n).is_file()), None)


def _setting(build: str, name: str) -> str | None:
    found = re.search(rf"^\s*{name}\s*=?\s*[\"']([\w.]+)[\"']", build, re.M)
    return found[1] if found else None


def _app_modules(root: Path) -> list[str]:
    folders = sorted({p.parent for n in BUILD for depth in ("*", "*/*") for p in root.glob(f"{depth}/{n}")})
    return [":" + ":".join(f.relative_to(root).parts) for f in folders if re.search(r"^\s*applicationId\b", _read(f, BUILD), re.M)]


def new_config(start: Path, file_key: str, module: str | None) -> tuple[Path, str]:
    """The root of the Gradle project and the text of a new screens.yaml without screens."""
    root = next((p for p in (start, *start.parents) if any((p / n).is_file() for n in SETTINGS)), None)
    if not root:
        raise UserError("Không thấy settings.gradle. Chạy lệnh này trong repo của app Android.")
    modules = [module if module.startswith(":") else f":{module}"] if module else _app_modules(root)
    if len(modules) != 1:
        raise UserError(f"Thêm --module để chọn module của app: {', '.join(modules) or 'không tìm thấy module nào có applicationId'}.")
    folder = root.joinpath(*modules[0].strip(":").split(":"))
    build = _read(folder, BUILD)
    if build is None:
        raise UserError(f"Không thấy build.gradle của module {modules[0]}.")
    package = _setting(build, "applicationId") or _setting(build, "namespace")
    if not package or not QUALIFIED.fullmatch(package):
        raise UserError(f"Không đọc được applicationId của module {modules[0]}. Tạo ui-match/screens.yaml bằng tay.")
    name = slug(root.name)
    data = {"project": name if PROJECT_NAME.fullmatch(name) else "app", "figma_file": file_key, "frame_unit": "dp",
            "android": {"module": modules[0], "package": package}}
    for key, source in (("main_source", "src/main"), ("test_source", "src/androidTest")):
        if not (folder / source / "java").is_dir() and (folder / source / "kotlin").is_dir():
            data["android"][key] = f"{folder.relative_to(root).as_posix()}/{source}/kotlin"
    return root, "# Screens that UI Match compares with Figma\n" + yaml.safe_dump(data, sort_keys=False) + "screens: []\n"


def with_screens(text: str, rows: list[dict]) -> str:
    """Adds screens to the text itself, so that comments and order stay."""
    found = re.search(r"^screens:[ \t]*(\[\s*\])?[ \t]*(#[^\n]*)?$", text, re.M)
    if not found:
        if re.search(r"^screens:", text, re.M):
            raise UserError("Không thêm được screen vào screens.yaml. Viết danh sách screens mỗi dòng một mục, rồi chạy lại.")
        text = f"{text.rstrip()}\nscreens:\n"
        found = re.search(r"^screens:()()$", text, re.M)
    rest = text[found.end():].lstrip("\n")
    first = None if found[1] else re.search(r"^( *)- ", rest, re.M)
    indent = first[1] if first else "  "
    def plain(value: str) -> str:  # YAML reads off, on, yes and no as true or false
        return value if isinstance(yaml.safe_load(value), str) else f'"{value}"'

    items = "".join(f'{indent}- id: {plain(r["id"])}\n{indent}  figma_node: "{r["figma_node"]}"\n{indent}  composable: {r["composable"]}\n'
                    + (f"{indent}  component: true\n" if r.get("component") else "") for r in rows)
    kept = rest.rstrip("\n")
    comment = f" {found[2]}" if found[2] else ""
    if first:  # new screens go below the ones that are there
        lines = kept.split("\n")
        end = next((i for i, line in enumerate(lines) if line and not line.startswith((" ", "#", "-"))), len(lines))
        before, after = "\n".join(lines[:end]).rstrip("\n") + "\n", "\n".join(lines[end:])
        return f"{text[:found.start()]}screens:{comment}\n{before}{items}{after}".rstrip("\n") + "\n"
    return f"{text[:found.start()]}screens:{comment}\n{items}{kept}".rstrip("\n") + "\n"


def declare(start: Path, file_key: str, frames: list[dict], module: str | None = None) -> tuple[RepoConfig, list[str]]:
    """Adds the frames to screens.yaml, which is created when there is none. Returns the ids of all these frames."""
    root = find_repo(start)
    if root:
        config = load_config(root)
        if config.figma_file != file_key:
            raise UserError(f"Repo này đã gắn với file Figma khác ({config.figma_file}). Mỗi repo dùng một file Figma. "
                            "Muốn xem file này thì tạo project không cần repo.")
        text = (config.dir / "screens.yaml").read_text(encoding="utf-8")
        known, used = {x.figma_node: x.id for x in config.screens}, {x.id for x in config.screens}
        main = config.package
        if (build := _read(config.module_dir, BUILD)) and (namespace := _setting(build, "namespace")):
            main = namespace
    else:
        root, text = new_config(start, file_key, module)
        data = yaml.safe_load(text)
        known, used = {}, set()
        main = _setting(_read(root.joinpath(*data["android"]["module"].strip(":").split(":")), BUILD), "namespace") or data["android"]["package"]
    rows = []
    for f in frames:
        if f["node_id"] not in known:
            known[f["node_id"]] = f.get("screen_id") or screen_id(f["name"], used)
            used.add(known[f["node_id"]])
            rows.append({"id": known[f["node_id"]], "figma_node": f["node_id"], "composable": f"{main}.ui.{composable_name(f['name'], bool(f.get('component')))}", "component": bool(f.get("component"))})
    path = root / "ui-match" / "screens.yaml"
    old = path.read_text(encoding="utf-8") if path.is_file() else None
    if rows:
        write_if_changed(path, with_screens(text, rows))
    try:
        config = load_config(root)
        if missing := [r["id"] for r in rows if not config.screen(r["id"])]:
            raise UserError(f"Không thêm được screen “{missing[0]}” vào screens.yaml.")
    except UserError:
        if old is None:
            path.unlink()
        else:
            path.write_text(old, encoding="utf-8", newline="\n")
        raise
    return config, [known[f["node_id"]] for f in frames]


# ---- Empty screens ---------------------------------------------------------------------------------------

def add_empty_screens(config: RepoConfig, ids: list[str]) -> list[str]:
    """Never touches a composable or a file that exists."""
    files, written = pipeline.sources(config), []
    for x in (config.screen(i) for i in ids):
        path = config.root.joinpath(config.main_source, *x.package.split("."), f"{x.name}.kt")
        if path.exists() or pipeline.declares(files, x):
            continue
        write_if_changed(path, f"package {x.package}\n\nimport androidx.compose.runtime.Composable\n\n"
                               f"/** Not built yet. Design: ui-match/specs/{x.id}.png, test case: ui-match/cases/{x.id}.md */\n"
                               f"@Composable\nfun {x.name}() {{\n}}\n")
        written.append(path.relative_to(config.root).as_posix())
    return written


def hints(config: RepoConfig, ids: list[str]) -> list[str]:
    """What the person or the agent has to do before the tests can run."""
    found = []
    build = _read(config.module_dir, BUILD) or ""
    if not re.search(r"ui[-.]test[-.]junit4", build):
        found.append(f"Module {config.module} chưa có thư viện Compose test: thêm ui-test-junit4 và ui-test-manifest vào build.gradle.")
    if re.search(r"^\s*applicationIdSuffix\b", build, re.M) and config.package == _setting(build, "applicationId"):
        found.append("Bản debug có applicationIdSuffix: thêm phần đuôi đó vào android.package trong screens.yaml.")
    states: dict[str, list[str]] = {}
    for x in config.screens:
        if not (x.fixture or x.render or x.prepare):
            states.setdefault(x.composable, []).append(x.id)
    for name, group in states.items():
        if len(group) > 1 and set(group) & set(ids):
            found.append(f"{', '.join(group)} cùng dùng {name.rpartition('.')[2]}: thêm fixture cho từng screen trong screens.yaml để hiện đúng trạng thái.")
    return found


# ---- All of it -------------------------------------------------------------------------------------------

def from_frames(store: Store, s: Session, folder: Path, client: figma.FigmaClient, file_key: str, frames: list[dict],
                module: str | None = None) -> dict:
    config, ids = declare(folder, file_key, frames, module)
    project = workflow.open_repo(store, s, config.root)
    workflow.sync(store, s, project, client, {i: config.screen(i).figma_node for i in ids})
    changed = workflow.gen(s, project)
    return {"project": project, "config": config, "ids": ids, "changed": changed, "empty": add_empty_screens(config, ids),
            "hints": hints(config, ids)}
