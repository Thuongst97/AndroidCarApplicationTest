"""Test cases straight from Figma, before the app has any UI: declares the frames in screens.yaml and
adds an empty composable for each new screen, so that the generated tests compile and fail."""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from pathlib import Path

import yaml
from sqlmodel import Session, select

from ..models import Project
from ..store import PROJECT_NAME, Store, UserError
from . import figma, pipeline, region, workflow
from .repo import QUALIFIED, SETTINGS, RepoConfig, find_repo, load_config, write_if_changed

KEYWORDS = set("as break class continue do else false for fun if in interface is null object package return super this throw "
               "true try typealias typeof val var when while".split())
BUILD = ("build.gradle.kts", "build.gradle")


# ---- Names -----------------------------------------------------------------------------------------------

def slug_words(text: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", text.lower().replace("đ", "d")).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z0-9]+", plain)


def slug(name: str) -> str:
    """`Điều hòa / Mặc định` -> `dieu_hoa_mac_dinh`."""
    return "_".join(slug_words(name))[:80].rstrip("_")


def _unnumbered(name: str) -> str:
    """Designers number their frames to sort them: `05 Climate`, `2.1 Climate`."""
    return re.sub(r"^\s*\d+(\.\d+)*[\s._-]+(?=[^\s/])", "", name)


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
    parts = _unnumbered(name).split("/")
    words = slug(next((p for p in parts if re.search(r"[^\W\d_]", p)), parts[0])).split("_")  # `2.1 / Climate` is Climate
    pascal = "".join(w[:1].upper() + w[1:] for w in words).removesuffix("Screen")
    return f"{'Figma' if not pascal or pascal[0].isdigit() else ''}{pascal}{'' if component and pascal else 'Screen'}"


def is_component(frame: dict, frames: list[dict]) -> bool:
    """A button or a popup on its own: a Figma component, or a frame clearly smaller than the screens of the file."""
    if frame.get("screen"):
        return False
    screens = [(f["w"], f["h"]) for f in frames if f.get("screen") or f["type"] in WHOLE and not f.get("parent") and not f.get("board")]
    if frame["type"] == "COMPONENT" or not screens:
        return frame["type"] == "COMPONENT"
    w, h = max(screens, key=lambda s: s[0] * s[1])
    return frame["w"] <= w and frame["h"] <= h and frame["w"] * frame["h"] < 0.6 * w * h


def exact(frames: list[dict]) -> list[dict]:
    """A person named each of these: all of them are taken, nothing is guessed but which ones are small parts."""
    return [{**f, "component": (f["w"], f["h"]) not in DISPLAYS and is_component(f, frames)} for f in frames]


# ---- Which frames ----------------------------------------------------------------------------------------

DISPLAYS = {(800, 480), (1024, 600), (1280, 480), (1280, 720), (1280, 800), (1920, 720), (1920, 1080), (1920, 1200), (2400, 900), (2560, 720), (2560, 1440),
            (1280, 768), (1440, 540), (1920, 1280), (2560, 1600), (2880, 1080), (3840, 720), (3840, 1080)}
WHOLE = ("FRAME", "GROUP", "INSTANCE", "RECTANGLE")  # what a screen can be on the page itself; a rectangle is a picture
DESIGN_AREA = 2_500_000  # larger than nearly every display
SCREEN_LONG, SCREEN_SHORT = 480, 240  # the smallest size that can be a display


def _is(frame: dict, sizes) -> bool:
    return any(abs(frame["w"] - w) <= 2 and abs(frame["h"] - h) <= 2 for w, h in sizes)


def arrange(frames: list[dict], sizes=()) -> set[tuple[int, int]]:
    """Finds the large frames that only hold screens and notes: they get `board`, the screens in them get `screen`.
    `sizes`: how large a screen is, when that is known, from the device or a person. Returns the sizes of the screens in boards."""
    inside: dict[str, list[dict]] = {}
    for f in frames:
        f.pop("board", None), f.pop("screen", None)
        if f.get("parent"):
            inside.setdefault(f["parent"], []).append(f)
    tops = [f for f in frames if f["node_id"] in inside and not f.get("parent")]
    known = {s for s in sizes if any(_is(f, [s]) for f in frames)}
    if not known:
        for top in tops:
            counts = Counter((f["w"], f["h"]) for f in inside[top["node_id"]] if max(f["w"], f["h"]) >= SCREEN_LONG and min(f["w"], f["h"]) >= SCREEN_SHORT
                             and f["w"] * f["h"] * 1.3 <= top["w"] * top["h"])
            display = (top["w"], top["h"]) in DISPLAYS
            likely = [s for s, n in counts.items() if (s in DISPLAYS or s[::-1] in DISPLAYS) and (n > 1 or not display) or n > 1 and not display]
            if likely:  # a panel in a screen can come more often than the screen, but is smaller
                known.add(max(likely, key=lambda s: (s in DISPLAYS or s[::-1] in DISPLAYS, s[0] * s[1])))
    found = set()
    for top in tops:
        if _is(top, known):
            continue
        for f in inside[top["node_id"]]:
            if _is(f, known):
                f["screen"] = top["board"] = True
                found.add((f["w"], f["h"]))
    return found


def designs(frames: list[dict], sizes=()) -> list[dict]:
    """The large frames that a person should look at to choose what to take, after `arrange`. Also the ones where no screen
    was recognised."""
    inside = Counter(f.get("parent") for f in frames)
    alike = Counter((f["w"], f["h"]) for f in frames if not f.get("parent"))  # several of one size are screens themselves
    return [f for f in frames if not f.get("parent") and (f.get("board") or f["type"] != "COMPONENT" and (inside[f["node_id"]] > 1 or alike[f["w"], f["h"]] == 1) and f["w"] * f["h"] >= DESIGN_AREA
                                                         and (f["w"], f["h"]) not in DISPLAYS and not _is(f, sizes))]


def choose(frames: list[dict], linked: str | None, wanted: list[str], everything: bool, sizes=()) -> tuple[list[dict], list[dict]]:
    """The frames to use and the ones left out. Without a choice: every frame that has the size of a screen,
    which is the size most frames have. Icons and notes on the same page have another one. Of a large frame with
    several screens, the screens."""
    if linked in {f["page"] for f in frames}:  # Figma puts the page into the link when nothing is selected
        frames, linked = [f for f in frames if f["page"] == linked] if not wanted and not everything else frames, None
    by_node = {f["node_id"]: f for f in frames}
    nodes = [w.replace("-", ":") for w in wanted] or ([linked] if linked and not everything else [])
    for n in nodes:  # drawn by a person on the picture of a frame
        if (drawn := region.parse(n)) and drawn.node in by_node:
            by_node[n] = {**by_node[drawn.node], "node_id": n, "name": f"{by_node[drawn.node]['name']} {len(by_node)}", "w": round(drawn.width), "h": round(drawn.height)}
    if nodes:
        if (missing := [n for n in nodes if n not in by_node]) and not wanted:
            raise UserError("Liên kết Figma này không trỏ tới một màn hình. Chọn cả khung của màn hình trong Figma rồi copy liên kết, "
                            "hoặc xóa phần từ “?node-id” trong liên kết để lấy mọi màn hình.")
        if missing:
            raise UserError(f"“{missing[0]}” không phải khung màn hình trong tệp này. Dùng --all để lấy mọi màn hình, "
                            "hoặc chọn bằng --frame. Xem danh sách bằng ui-match frames.")
        arrange(frames, sizes)
        picked = [by_node[n] for n in dict.fromkeys(nodes)]
        if not wanted and picked[0].get("board"):
            picked = [f for f in frames if f.get("parent") == linked and f.get("screen")]
        return picked, []
    arrange(frames, sizes)
    screens = [f for f in frames if f.get("screen") or f["type"] in WHOLE and not f.get("parent") and not f.get("board")]
    if not screens:
        raise UserError("Tệp Figma này không có khung nào ở cấp ngoài cùng.")
    counts = Counter((f["w"], f["h"]) for f in screens)
    size = max(counts, key=lambda s: (counts[s], s[0] * s[1]))
    known = [s for s in sizes if any(_is(f, [s]) for f in screens)]
    chosen = [f for f in screens if (_is(f, known) if known else (f["w"], f["h"]) == size or f.get("screen"))]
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
        raise UserError("Không thấy settings.gradle. Chạy lệnh này trong kho mã của ứng dụng Android.")
    modules = [module if module.startswith(":") else f":{module}"] if module else _app_modules(root)
    if len(modules) != 1:
        raise UserError(f"Thêm --module để chọn mô-đun của ứng dụng: {', '.join(modules) or 'không tìm thấy mô-đun nào có applicationId'}.")
    folder = root.joinpath(*modules[0].strip(":").split(":"))
    build = _read(folder, BUILD)
    if build is None:
        raise UserError(f"Không thấy build.gradle của mô-đun {modules[0]}.")
    package = _setting(build, "applicationId") or _setting(build, "namespace")
    if not package or not QUALIFIED.fullmatch(package):
        raise UserError(f"Không đọc được applicationId của mô-đun {modules[0]}. Tạo ui-match/screens.yaml bằng tay.")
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
            raise UserError("Không thêm được màn hình vào screens.yaml. Viết danh sách màn hình mỗi dòng một mục, rồi chạy lại.")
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


def declare(start: Path, file_key: str, frames: list[dict], module: str | None = None, projects: dict[str, str] | None = None) -> tuple[RepoConfig, list[str]]:
    """Adds the frames to screens.yaml, which is created when there is none. Returns the ids of all these frames.
    `projects`: name -> repository of the projects there are; two folders can both be called app."""
    root = find_repo(start)
    if root:
        config = load_config(root)
        if config.figma_file != file_key:
            raise UserError(f"Kho mã này đã gắn với tệp Figma khác ({config.figma_file}). Mỗi kho mã dùng một tệp Figma. "
                            "Muốn xem tệp này thì tạo dự án không cần kho mã.")
        text = (config.dir / "screens.yaml").read_text(encoding="utf-8")
        known, used = {x.figma_node: x.id for x in config.screens}, {x.id for x in config.screens}
        main = config.package
        if (build := _read(config.module_dir, BUILD)) and (namespace := _setting(build, "namespace")):
            main = namespace
    else:
        root, text = new_config(start, file_key, module)
        data = yaml.safe_load(text)
        taken = {name for name, repo in (projects or {}).items() if Path(repo) != root}
        if data["project"] in taken:
            free = next(name for n in range(2, len(taken) + 3) if (name := f"{data['project']}_{n}") not in taken)
            text = text.replace(f"project: {data['project']}\n", f"project: {free}\n", 1)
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
    if rows or old is None:
        write_if_changed(path, with_screens(text, rows) if rows else text)
    try:
        config = load_config(root)
        if missing := [r["id"] for r in rows if not config.screen(r["id"])]:
            raise UserError(f"Không thêm được màn hình “{missing[0]}” vào screens.yaml.")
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
        found.append(f"Mô-đun {config.module} chưa có thư viện kiểm thử Compose: thêm ui-test-junit4 và ui-test-manifest vào build.gradle.")
    if re.search(r"^\s*applicationIdSuffix\b", build, re.M) and config.package == _setting(build, "applicationId"):
        found.append("Bản debug có applicationIdSuffix: thêm phần đuôi đó vào android.package trong screens.yaml.")
    states: dict[str, list[str]] = {}
    for x in config.screens:
        if not (x.fixture or x.render or x.prepare):
            states.setdefault(x.composable, []).append(x.id)
    for name, group in states.items():
        if len(group) > 1 and set(group) & set(ids):
            found.append(f"{', '.join(group)} cùng dùng {name.rpartition('.')[2]}: thêm fixture cho từng màn hình trong screens.yaml để hiện đúng trạng thái.")
    return found


# ---- All of it -------------------------------------------------------------------------------------------

def repositories(s: Session) -> dict[str, str]:
    return {p.name: p.repo_dir for p in s.exec(select(Project)).all() if p.repo_dir}


def from_frames(store: Store, s: Session, folder: Path, client: figma.FigmaClient, file_key: str, frames: list[dict],
                module: str | None = None) -> dict:
    config, ids = declare(folder, file_key, frames, module, repositories(s))
    project = workflow.open_repo(store, s, config.root)
    workflow.sync(store, s, project, client, {i: config.screen(i).figma_node for i in ids})
    changed = workflow.gen(s, project)
    return {"project": project, "config": config, "ids": ids, "changed": changed, "empty": add_empty_screens(config, ids),
            "hints": hints(config, ids)}
