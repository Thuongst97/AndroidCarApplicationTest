"""What was last read from Figma, and what is different now.

Figma gives a layer a new id when it is copied or drawn again, but not every time it is edited. So neither the same id nor
another one says whether a screen changed. Two things do: the version of the file, which is quick to ask for and does not count
against the monthly limit of a View seat, and the content of the layers, compared one by one."""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

from sqlmodel import Session

from ..models import Project
from ..store import Store, UserError, spec_hash, text_of
from . import codegen, figma, pick, region, workflow
from .repo import RepoConfig, load_config, write_if_changed

# What can be seen of a layer. Names, ids and the place on the canvas are left out.
SEEN = ("type", "visible", "opacity", "blendMode", "fills", "strokes", "strokeWeight", "strokeAlign", "individualStrokeWeights", "effects", "cornerRadius", "rectangleCornerRadii",
        "characters", "style", "characterStyleOverrides", "styleOverrideTable", "componentId", "clipsContent", "arcData", "rotation", "isMask")
ALIKE = 0.6  # of the words of two screens, to call one a new version of the other


# ---- What the repository remembers -----------------------------------------------------------------------

def path_of(config: RepoConfig) -> Path:
    return config.dir / "design.json"


def load(config: RepoConfig) -> dict:
    """{link, version, screens: {id: hash of what is seen}, left_out: node ids that somebody looked at and did not take}"""
    try:
        data = json.loads(path_of(config).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return {"schema_version": 1, "link": data.get("link"), "version": data.get("version"), "screens": data.get("screens") or {}, "left_out": data.get("left_out") or []}


def save(config: RepoConfig, data: dict) -> None:
    known = {x.id for x in config.screens}
    data["screens"] = {k: v for k, v in sorted(data["screens"].items()) if k in known}
    write_if_changed(path_of(config), text_of(data))


def look_of(frame: dict) -> str:
    """Two frames that look the same have the same value, wherever they are and whatever their ids are."""
    origin = frame["absoluteBoundingBox"]

    def part(layer: dict) -> list:
        box = layer.get("absoluteBoundingBox")
        place = [round(box["x"] - origin["x"], 1), round(box["y"] - origin["y"], 1), round(box["width"], 1), round(box["height"], 1)] if box else None
        return [place, {k: layer[k] for k in SEEN if k in layer}, [part(c) for c in layer.get("children", []) if c.get("visible", True)]]

    return hashlib.sha256(json.dumps(part(frame), sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


# ---- The layers, kept between two commands ---------------------------------------------------------------

def _layers_file(store: Store, key: str) -> Path:
    return store.dir / "overviews" / f"{key}_layers.json.gz"


def keep_layers(store: Store, key: str, layers: dict[str, dict]) -> None:
    _layers_file(store, key).write_bytes(gzip.compress(json.dumps({"layers": layers}).encode(), 3))


def kept_layers(store: Store, key: str) -> dict[str, dict]:
    try:
        return json.loads(gzip.decompress(_layers_file(store, key).read_bytes()))["layers"]
    except (OSError, ValueError, KeyError, EOFError):
        return {}


# ---- Comparing -------------------------------------------------------------------------------------------

def pairs(old: dict, new: dict) -> tuple[list[tuple[dict, dict]], list[dict], list[dict]]:
    """Elements that belong together, the added and the removed ones. By id, and by name where the id is new."""
    before = {e["node_id"]: e for e in old["elements"] if e.get("node_id")}
    both, added = [], []
    for e in new["elements"]:
        if a := before.pop(e.get("node_id"), None):
            both.append((a, e))
        else:
            added.append(e)
    names = {e["id"]: e for e in before.values()}
    left = []
    for e in added:
        if (a := names.pop(e["id"], None)) and before.pop(a["node_id"], None):
            both.append((a, e))
        else:
            left.append(e)
    return both, left, list(before.values())


def differences(old: dict, new: dict) -> list[dict]:
    both, added, removed = pairs(old, new)
    found = [{"element_id": e["id"], "change": "added", "text": e["text"], **e["bounds_dp"]} for e in added]
    found += [{"element_id": e["id"], "change": "removed", "text": e["text"]} for e in removed]
    for a, b in both:
        flat_a, flat_b = ({"text": e["text"], **e["bounds_dp"], **(e["text_style"] or {}), "radius": e.get("radius_dp")} for e in (a, b))
        found += [{"element_id": a["id"], "change": k, "from": flat_a.get(k), "to": flat_b.get(k)} for k in {**flat_a, **flat_b} if flat_a.get(k) != flat_b.get(k)]
    if old["frame"]["w"] != new["frame"]["w"] or old["frame"]["h"] != new["frame"]["h"]:
        found.append({"element_id": "", "change": "size", "from": f"{old['frame']['w']}x{old['frame']['h']}", "to": f"{new['frame']['w']}x{new['frame']['h']}"})
    return found


def to_do(changes: list[dict], picture: bool) -> list[str]:
    """What the change means for the code. The capture test itself is generated and never written by hand."""
    kinds = {c["change"] for c in changes}
    if kinds & {"added", "removed", "text"}:
        return ["update_tests", "update_implementation"]
    return ["update_implementation"] if kinds or picture else []


def _words(texts) -> set[str]:
    return {t.casefold() for t in texts if t}


def alike(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def check(store: Store, project: Project, client, link: str | None = None, fresh: bool = True) -> dict:
    """Changes nothing in the repository. {changed, screens: [...], new: [...]}. Without `fresh`: with what was read last."""
    config = workflow.config_of(project)
    if not config or not config.screens:
        raise UserError("Kho mã chưa có màn hình nào để so với bản thiết kế mới.")
    known, link = load(config), link or load(config)["link"]
    key = config.figma_file
    if link and figma.parse_link(link)[0] != key:
        raise UserError("Liên kết này là của tệp Figma khác. Mỗi kho mã dùng một tệp Figma.")
    version = client.version(key) if fresh else None
    report = {"schema_version": 1, "link": link, "version": version, "quick_check": version is not None}
    if version and version == known["version"]:
        return {**report, "changed": False, "screens": [{"screen_id": x.id, "status": "same", "do": []} for x in config.screens], "new": []}

    bases = list(dict.fromkeys(region.base(x.figma_node) for x in config.screens))
    frames, taken = [], {region.base(x.figma_node) for x in config.screens}
    if link:
        if not fresh:
            client.know(key, kept_layers(store, key))
        design = pick.outline(store, lambda: client, link, fresh=fresh, also=bases)
        report["version"] = design.get("version")
        frames = pick.split(design["frames"], pick.display_of(design["frames"]))
        frames = [*frames[0], *(f for f in frames[1] if f["w"] * f["h"] < pick.SMALL_PART * 1920 * 1080)]
    layers = client.layers(key, bases)
    keep_layers(store, key, {**kept_layers(store, key), **layers} if link else layers)
    free = {f["node_id"]: f for f in frames if f["node_id"] not in taken}
    words = {n: _words(f["texts"]) for n, f in free.items()}
    rows = []
    for x in config.screens:
        old = codegen.read_spec(config, x.id)
        said = _words(e["text"] for e in old["elements"]) if old else set()
        near = sorted(((alike(said, words[n]), n) for n in free), reverse=True)[:2]
        base, node = region.base(x.figma_node), x.figma_node
        if base not in layers:  # copied or drawn again: the same screen has another id now
            sure = near and near[0][0] >= ALIKE and (len(near) == 1 or near[0][0] - near[1][0] >= 0.1)
            layer = sure and client.layers(key, [near[0][1]]).get(near[0][1])
            if not layer:
                rows.append({"screen_id": x.id, "status": "gone", "do": ["ask_person"], "figma_node": x.figma_node,
                             "maybe": [{"node_id": n, "name": free[n]["name"], "alike": round(a, 2)} for a, n in near if a > 0.3]})
                continue
            node = near[0][1] + x.figma_node[len(base):]
            free.pop(near[0][1])
        else:
            layer = layers[base]
        frame = layer
        if region.parse(node):
            cut = region.cut(layer, node)
            if not cut:
                rows.append({"screen_id": x.id, "status": "gone", "do": ["ask_person"], "figma_node": x.figma_node, "maybe": []})
                continue
            frame = cut.frame
        new = figma.to_spec(frame, x.id, key, project.frame_unit, project.density_dpi, background=x.background if x.component else None)
        changes = differences(old, new) if old else []
        look = known["screens"].get(x.id)
        picture = look is not None and look != look_of(frame)
        moved = node != x.figma_node
        row = {"screen_id": x.id, "status": "changed" if changes or not old else "picture" if picture else "moved" if moved or old and spec_hash(old) != spec_hash(new) else "same",
               "do": to_do(changes, picture) if old else ["write_tests"], "figma_node": node, "changes": changes[:200]}
        if moved:
            row["old_node"] = x.figma_node
        rows.append(row)
    said = {x.id: _words(e["text"] for e in spec["elements"]) for x in config.screens if (spec := codegen.read_spec(config, x.id))}
    fresh = []
    for n, f in free.items():
        if n in known["left_out"]:
            continue
        like = max(((alike(words[n], w), sid) for sid, w in said.items()), default=(0, None))
        fresh.append({**pick.brief(f), "do": ["write_tests", "implement"], **({"like": like[1]} if like[0] >= ALIKE else {})})
    return {**report, "changed": any(r["status"] != "same" for r in rows) or bool(fresh), "screens": rows, "new": fresh}


def seen(store: Store, project: Project, client, link: str | None = None) -> list[str]:
    """Everything that is not taken now was looked at: do not list it as new again. Returns the screens that still wait for an update."""
    config = workflow.config_of(project)
    known = load(config)
    known["link"] = link or known["link"]
    report = check(store, project, client, known["link"], fresh=False)
    if known["link"]:
        known["left_out"] = sorted({*known["left_out"], *(f["node_id"] for f in report["new"])})
    waiting = [r["screen_id"] for r in report["screens"] if r["status"] != "same"]
    known["version"] = None if waiting else report["version"]  # the quick check must not hide them
    save(config, known)
    return waiting


# ---- Taking the new design -------------------------------------------------------------------------------

def carry(lock: dict, screen_id: str, old: dict, new: dict) -> None:
    """The tags stay with their elements when those have new ids. Otherwise the code would lose every tag."""
    elements = lock["screens"].get(screen_id, {}).get("elements", {})
    for a, b in pairs(old, new)[0]:
        if a["node_id"] != b["node_id"] and a["node_id"] in elements and b["node_id"] not in elements:
            elements[b["node_id"]] = elements.pop(a["node_id"])


def apply(store: Store, s: Session, project: Project, client, chosen: dict[str, str | None]) -> dict:
    """`chosen`: screen -> its new node, or None for the one it has. A screen with a new node and another look has to be reviewed again."""
    config = workflow.config_of(project)
    if project.lock_hash != config.lock_hash():
        workflow.gen(s, project)  # says what is wrong
    if unknown := next((n for n in chosen if not config.screen(n)), None):
        raise UserError(f"Không có màn hình “{unknown}” trong dự án {project.name}.")
    path, lock = config.dir / "screens.yaml", config.read_lock()
    text, before = path.read_text(encoding="utf-8"), {n: codegen.read_spec(config, n) for n in chosen}
    looks = load(config)["screens"]
    client.know(config.figma_file, kept_layers(store, config.figma_file))
    moved = {n: node for n, node in chosen.items() if node and node != config.screen(n).figma_node}
    try:
        if moved:
            pick.point_to(config, moved)
            config = load_config(config.root)
        workflow.sync(store, s, project, client, {n: config.screen(n).figma_node for n in chosen})
    except Exception:
        path.write_text(text, encoding="utf-8", newline="\n")
        raise
    for n in chosen:
        if before[n]:
            carry(lock, n, before[n], codegen.read_spec(config, n))
    config.write_lock(lock)
    project.lock_hash = config.lock_hash()
    now = load(config)["screens"]
    again = [n for n in moved if looks.get(n) != now.get(n)]
    project.approved = {k: v for k, v in project.approved.items() if k not in {f"cases:{n}" for n in again}}
    changed = workflow.gen(s, project)
    return {"schema_version": 1, "updated": list(chosen), "review_again": again, "changed_files": changed,
            "images": {n: f"ui-match/specs/{n}.png" for n in chosen}}


def save_report(store: Store, project: Project, report: dict) -> dict:
    """For the page Designs."""
    (store.dir / "overviews" / f"updates-{project.id}.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    return report


def update(store: Store, s: Session, project: Project, client, chosen: dict[str, str | None], link: str | None = None) -> dict:
    """Takes the new design of these screens. The node is looked up where none is given."""
    known = load(workflow.config_of(project))
    link = link or known["link"]
    read = pick.outline(store, lambda: client, link).get("version") if link else None
    now = client.version(project.figma_file)
    fresh = not link or bool(now) and now != read  # somebody edited the file after the last look
    if fresh:
        known["version"] = None
        save(workflow.config_of(project), known)
    rows = {r["screen_id"]: r for r in check(store, project, client, link, fresh=fresh)["screens"]}
    chosen = {n: node or (r["figma_node"] if (r := rows.get(n)) and r["status"] != "gone" else None) for n, node in chosen.items()}
    if lost := next((n for n, node in chosen.items() if not node and n in rows), None):
        raise UserError(f"{lost} không còn trong Figma. Chọn khung khác bằng --apply {lost}=<node id>.")
    done = apply(store, s, project, client, chosen)
    left = check(store, project, client, link, fresh=False)
    if not left["changed"]:
        seen(store, project, client, link)
    save_report(store, project, left)
    return done | {"still_waiting": [r["screen_id"] for r in left["screens"] if r["status"] != "same"], "new": [f["node_id"] for f in left["new"]]}
