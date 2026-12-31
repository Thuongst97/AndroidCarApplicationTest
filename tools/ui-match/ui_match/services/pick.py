"""The screens in a large design, from one link: an agent decides which frames are screens, a person reviews them afterwards.

Designs of car makers hold titles, version tables, notes and many screens in one place. This gives the agent what it needs
to tell them apart. The design is read once and kept, because Figma allows an account that can only view a file very few
calls a month."""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from datetime import datetime, timezone

from sqlmodel import Session, delete, select

from ..models import Capture, Design, Project, Screen
from ..store import Store, UserError
from . import codegen, design, figma, region, runner, start, workflow
from .repo import RepoConfig, load_config, write_if_changed

LAST = "Đây là màn hình cuối cùng của dự án. Muốn bỏ hết thì xóa dự án."
SIZE = re.compile(r"(\d{2,5})\s*[x×]\s*(\d{2,5})")
POPUP = re.compile(r"(?i)pop[\s_-]?(up|over)|dialog|modal|toast|snack|overlay|tooltip|drop[\s_-]?down|bottom[\s_-]?sheet|(?<![a-z])(alert|menu|osd|hud)(?![a-z])")
SMALL_PART = 0.6  # of the area of the display: what is smaller is a popup or a button


def size_of(text: str) -> tuple[int, int] | None:
    if not text:
        return None
    if not (m := SIZE.fullmatch(text.strip())):
        raise UserError("--size phải có dạng 1920x720.")
    return int(m[1]), int(m[2])


# ---- The design, read once -------------------------------------------------------------------------------

def outline(store: Store, client, link: str, fresh: bool = False, also: list[str] = ()) -> dict:
    """{file_key, read, frames}. `client` is a function, because nothing is asked when the design was read before.
    The layers of what may be a screen, and of `also`, are kept as well: taking them later needs only their pictures."""
    key, node = figma.parse_link(link)
    file = store.overview_file(key, f"outline {node or 'all'}").with_suffix(".json")
    if file.is_file() and not fresh:
        return json.loads(file.read_text(encoding="utf-8"))
    data = {"file_key": key, "version": client().version(key), "read": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "frames": client().outline(key, node)}
    file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    if not client().partial:
        screens, beside = split(data["frames"], display_of(data["frames"]))
        have = client().known(key)
        design.keep_layers(store, key, {n: have[n] for n in (*(f["node_id"] for f in (*screens, *beside[:150])), *also) if n in have})
    return data


def _words(text: str) -> list[str]:
    return [w for w in start.slug_words(text) if len(w) > 1 or w.isdigit()]


def candidates(frames: list[dict], text: str, size: tuple[int, int] | None = None, most: int = 15) -> list[dict]:
    """The frames that have the words of `text` in their name, title, place or in what they show. Best first."""
    wanted = set(_words(text))
    if not wanted:
        return []
    where = [{part: set(_words(" ".join(f[part]) if isinstance(f[part], list) else f[part] or "")) for part in ("name", "title", "path", "texts")} for f in frames]
    often = Counter(w for x in where for w in set().union(*x.values()) & wanted)
    rare = {w: math.log(1 + len(frames) / n) for w, n in often.items()}  # a word on every screen says little
    found = []
    for f, x in zip(frames, where):
        score = sum(rare[w] * max(weight for part, weight in (("name", 3), ("title", 3), ("path", 2), ("texts", 1)) if w in x[part]) for w in wanted if any(w in p for p in x.values()))
        if score:
            fits = fits_display(f, size)
            found.append((score * (1.5 if fits else 1), f, fits))
    found.sort(key=lambda s: (-s[0], s[1]["w"] * s[1]["h"]))  # a sheet has the words of all its screens
    return [brief(f) | {"display_shape": fits} for score, f, fits in found[:most]]


def fits_display(frame: dict, size: tuple[int, int] | None) -> bool | None:
    """Whether it has the shape of the display. None: the display is not known."""
    return abs(frame["w"] / frame["h"] / (size[0] / size[1]) - 1) < 0.02 if size else None


def display_of(frames: list[dict]) -> tuple[int, int] | None:
    """The size that the screens of this design have. A panel in a screen can come more often than the screen, but is smaller."""
    counts = Counter((f["w"], f["h"]) for f in frames if f["w"] >= start.SCREEN_LONG and f["h"] >= start.SCREEN_SHORT)
    known = [z for z in counts if z in start.DISPLAYS]
    return max(known or [z for z, n in counts.items() if n > 1], key=lambda z: (counts[z] > 1, z[0] * z[1]), default=None)


def _holds(a: dict, b: dict) -> bool:
    return a["x"] <= b["x"] + 1 and a["y"] <= b["y"] + 1 and a["x"] + a["w"] >= b["x"] + b["w"] - 1 and a["y"] + a["h"] >= b["y"] + b["h"] - 1


def split(frames: list[dict], size: tuple[int, int] | None) -> tuple[list[dict], list[dict]]:
    """What may be a screen, and what lies beside the screens and has words on it: popups, but also notes and tables."""
    screens: list[dict] = []
    def holds_screens(f):  # a sheet can have the shape of the display by chance
        return f["w"] > size[0] * 1.02 and sum((x["w"], x["h"]) == size and x["page"] == f["page"] and _holds(f, x) for x in frames) > 1

    for f in sorted(frames, key=lambda f: -f["w"] * f["h"]):  # a panel of the same shape inside a screen is no screen
        if size and fits_display(f, size) and f["w"] >= min(start.SCREEN_LONG, size[0]) and not any(x["page"] == f["page"] and _holds(x, f) for x in screens) and not holds_screens(f):
            screens.append(f)
    beside: list[dict] = []
    for f in sorted(frames, key=lambda f: -f["w"] * f["h"]):
        near = [x for x in screens if x["page"] == f["page"]]
        if f["texts"] and not any(_holds(x, f) or _holds(f, x) for x in near) and not any(x["page"] == f["page"] and _holds(x, f) for x in beside):
            beside.append(f)
    def place(f):
        return f["page"], round(f["y"] / 50), f["x"]
    return sorted(screens, key=place), sorted(beside, key=place)


def parts(frames: list[dict], screens: list[dict], beside: list[dict]) -> list[dict]:
    """Small UI that `split` does not list: popups drawn on a screen, told by their names, and things without words beside the screens. Each once."""
    listed = {f["node_id"] for f in (*screens, *beside)}
    found: dict[tuple, dict] = {}
    for f in sorted(frames, key=lambda f: -f["w"] * f["h"]):
        same_page = [x for x in screens if x["page"] == f["page"]]
        if f["node_id"] in listed or any(_holds(f, x) for x in same_page):
            continue
        on = next((x for x in same_page if _holds(x, f)), None)
        if on and POPUP.search(f["name"]) or not on and not f["texts"] and same_page and not figma.nameless(f["name"]) and not any(x["page"] == f["page"] and _holds(x, f) for x in (*beside, *found.values())):
            found.setdefault((f["name"], f["w"], f["h"], *f["texts"]), {**f, "on": on and on["node_id"]})
    return list(found.values())


def brief(f: dict) -> dict:
    return {"node_id": f["node_id"], "name": f["name"], "title": f["title"], "path": " / ".join(f["path"]), "size": f"{f['w']}x{f['h']}", "texts": f["texts"][:12]}


# ---- Taking the screens ----------------------------------------------------------------------------------

def exact_nodes(client, key: str, nodes: list[str], size: tuple[int, int] | None) -> dict[str, dict]:
    """What was asked for -> a frame for `start.from_frames`. A frame drawn smaller than the display is brought to its size."""
    tops = {f["node_id"]: f for f in client.exactly(key, list(dict.fromkeys(region.base(n) for n in nodes)))}
    found = {}
    for node in nodes:
        f = tops[region.base(node)]
        if part := region.parse(node):
            f = {**f, "node_id": node, "w": round(part.width), "h": round(part.height)}
        elif size and fits_display(f, size) and (f["w"], f["h"]) != size:
            f = {**f, "node_id": f"{node}@0,0,{f['w']},{f['h']}={size[0]}x{size[1]}", "w": size[0], "h": size[1]}
        found[node] = f
    if size:
        parts = {f["node_id"]: f["w"] <= size[0] and f["h"] <= size[1] and f["w"] * f["h"] < SMALL_PART * size[0] * size[1] for f in found.values()}
    else:
        parts = {f["node_id"]: f["component"] for f in start.exact(list(found.values()))}
    return {n: {**f, "component": parts[f["node_id"]]} for n, f in found.items()}


def take(store: Store, s: Session, config: RepoConfig, client, key: str, chosen: dict[str, str], size: tuple[int, int] | None, link: str) -> dict:
    """`chosen`: name -> node. `Seat / Heating` becomes the screen seat_heating, a state of the composable SeatScreen.
    A screen that has another node gets the new one, as long as no person approved it."""
    project = workflow.open_repo(store, s, config.root)
    twice = [n for n, times in Counter(chosen.values()).items() if times > 1]
    if twice:
        raise UserError(f"Khung {twice[0]} được chọn cho nhiều màn hình.")
    known = {x.id: x for x in config.screens}
    titles, chosen = {start.screen_id(n, set()): n for n in chosen}, {start.screen_id(n, set()): node for n, node in chosen.items()}
    for name in chosen:
        if name in known and approved(project, name):
            raise UserError(f"Người dùng đã duyệt {name}. Muốn đổi khung thì họ phải chọn lại ở trang Thiết kế.")
    client.know(key, design.kept_layers(store, key))
    frames = exact_nodes(client, key, list(chosen.values()), size)
    rows, moved = [], {}
    for name, node in chosen.items():
        f = {**frames[node], "screen_id": name, "name": titles[name]}
        if owner := next((x.id for x in config.screens if x.figma_node == f["node_id"] and x.id != name), None):
            raise UserError(f"Khung {node} đã là màn hình {owner}.")
        if name in known and known[name].figma_node != f["node_id"]:
            moved[name] = f["node_id"]
        rows.append(f)
    if moved:
        point_to(config, moved)
        project.approved = {k: v for k, v in project.approved.items() if k not in {f"cases:{n}" for n in moved}}
        workflow.save_approvals(s, project)
    done = start.from_frames(store, s, config.root, client, key, rows)
    design.seen(store, done["project"], client, link)
    return done


def approved(project: Project, name: str) -> bool:
    seen = project.approved.get(f"cases:{name}")
    return not seen["notes"] if seen else f"screen:{name}" in project.approved  # with notes, the person asked for a change


def point_to(config: RepoConfig, nodes: dict[str, str]) -> None:
    """Changes only the `figma_node` of these screens, in the text itself."""
    path = config.dir / "screens.yaml"
    old = text = path.read_text(encoding="utf-8")
    for name, node in nodes.items():
        text = re.sub(rf"(?m)^(\s*-\s+id:\s*[\"']?{re.escape(name)}[\"']?[ \t]*(?:#.*)?\n(?:(?!\s*-\s).*\n)*?\s*figma_node:\s*)(\"[^\"]*\"|'[^']*'|\S+)", lambda m, node=node: f'{m[1]}"{node}"', text, count=1)
    write_if_changed(path, text)
    try:
        now = load_config(config.root)
        if any(not (x := now.screen(n)) or x.figma_node != node for n, node in nodes.items()):
            raise UserError("Không đổi được figma_node trong screens.yaml. Hãy sửa bằng tay rồi chạy lại.")
    except UserError:
        path.write_text(old, encoding="utf-8", newline="\n")
        raise


def drop(store: Store, s: Session, project: Project, screen: Screen) -> None:
    """A person does not want this screen: takes back what was made for it, and its results. Code that somebody wrote stays."""
    config = workflow.config_of(project)
    if config and config.screen(screen.name):
        if len(config.screens) == 1:
            raise UserError(LAST)
        files = runner.forget_screen(store, s, screen)
        _undeclare(s, project, config, screen)
    else:
        files = runner.forget_screen(store, s, screen)
    for table, place in ((Design, store.design_file), (Capture, store.capture_file)):
        files += [place(i, ext) for i in s.exec(select(table.id).where(table.screen_id == screen.id)) for ext in ("png", "json")]
        s.exec(delete(table).where(table.screen_id == screen.id))
    project.approved = {k: v for k, v in project.approved.items() if k not in (f"cases:{screen.name}", f"screen:{screen.name}")}
    s.delete(screen)
    workflow.save_approvals(s, project)
    s.commit()
    for file in files:
        file.unlink(missing_ok=True)


def _undeclare(s: Session, project: Project, config: RepoConfig, screen: Screen) -> None:
    """Takes the screen out of screens.yaml, with the files that were generated for it."""
    spec = config.screen(screen.name)
    before = codegen.generate(config, config.read_lock())
    path = config.dir / "screens.yaml"
    old = path.read_text(encoding="utf-8")
    item = re.search(rf"(?m)^([ \t]*)-[ \t]+id:[ \t]*[\"']?{re.escape(screen.name)}[\"']?[ \t]*(?:#.*)?\n(?:\1[ \t]+\S.*\n?|[ \t]*\n)*", old)
    path.write_text(old[:item.start()] + old[item.end():] if item else old, encoding="utf-8", newline="\n")
    try:
        config = load_config(config.root)
        if config.screen(screen.name):
            raise UserError("Không bỏ được màn hình khỏi screens.yaml. Hãy xóa bằng tay.")
    except UserError:
        path.write_text(old, encoding="utf-8", newline="\n")
        raise
    known = design.load(config)
    known["left_out"] = sorted({*known["left_out"], region.base(spec.figma_node)} - {region.base(x.figma_node) for x in config.screens})  # not listed as new again
    design.save(config, known)
    workflow.gen(s, project)
    for file in {*before} - {*codegen.generate(config, config.read_lock())}:
        file.unlink(missing_ok=True)
    for file in (config.spec_path(screen.name), config.spec_path(screen.name, "png"), config.dir / "behaviour" / f"{screen.name}.yaml"):
        file.unlink(missing_ok=True)
    if not any(x.composable == spec.composable for x in config.screens):
        stub = config.root.joinpath(config.main_source, *spec.package.split("."), f"{spec.name}.kt")
        if stub.is_file() and re.search(r"Not built yet\..*\n@Composable\nfun \w+\(\) \{\s*\}\s*$", stub.read_text(encoding="utf-8")):  # nobody wrote anything into it
            stub.unlink()
