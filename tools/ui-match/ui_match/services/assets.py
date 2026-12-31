"""The icons and pictures in the design of the screens, as files for the app.

An icon becomes SVG and, when it is simple enough, an Android vector drawable. A photo becomes PNG or keeps the format it was
put into Figma with. Files go to `ui-match/assets/`; an agent copies what the app needs into its resources."""
from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from collections import defaultdict

from ..store import Store, UserError, text_of
from . import design, figma, region, start
from .repo import RepoConfig, write_if_changed

SHAPES = {"VECTOR", "BOOLEAN_OPERATION", "STAR", "REGULAR_POLYGON", "LINE", "ELLIPSE", "RECTANGLE"}
DRAWN = {"VECTOR", "BOOLEAN_OPERATION", "STAR", "REGULAR_POLYGON"}  # what Compose cannot draw with a modifier
ICON = 256  # a larger group of shapes is a panel with icons in it
DENSITY = {1: "mdpi", 1.5: "hdpi", 2: "xhdpi", 3: "xxhdpi", 4: "xxxhdpi"}


def _picture(layer: dict) -> str | None:
    return next((f.get("imageRef") for f in layer.get("fills") or [] if f.get("type") == "IMAGE" and f.get("visible", True) and f.get("imageRef")), None)


def _kinds(layer: dict) -> set[str]:
    """The types of the layers in it that hold no others."""
    inside = [c for c in layer.get("children", []) if c.get("visible", True)]
    return {layer["type"]} if not inside or layer["type"] == "BOOLEAN_OPERATION" else set().union(*map(_kinds, inside))


def _has_picture(layer: dict) -> bool:
    return bool(_picture(layer)) or any(_has_picture(c) for c in layer.get("children", []) if c.get("visible", True))


def _holds_icon(layer: dict) -> bool:
    """A button around an icon: only what is in it is the icon."""
    inside = [c for c in layer.get("children", []) if c.get("visible", True)]
    if layer["type"] in ("INSTANCE", "COMPONENT"):
        return False
    return any(c["type"] in ("INSTANCE", "COMPONENT") or _holds_icon(c) for c in inside) or layer["name"].startswith("#") and any(c.get("children") for c in inside)


FILE = re.compile(r"[a-z0-9_]+\.(svg|png|jpg|webp|gif)")


def find(frame: dict) -> list[dict]:
    """The topmost layers that are one icon or one picture: {node_id, name, kind, look, ref, bounds}"""
    origin, found = frame["absoluteBoundingBox"], []

    def walk(layer: dict, top: bool) -> None:
        box = layer.get("absoluteBoundingBox")
        if not layer.get("visible", True) or not box or layer.get("opacity", 1) == 0:
            return
        inside = [c for c in layer.get("children", []) if c.get("visible", True)]
        kind, ref = None, _picture(layer)
        if ref:
            kind = "background" if inside else "picture"  # what lies on it must not be in the file
        elif not top and not _has_picture(layer) and not _holds_icon(layer):
            kinds = _kinds(layer)
            if kinds <= SHAPES and kinds & DRAWN and (max(box["width"], box["height"]) <= ICON or not inside or layer["type"] == "BOOLEAN_OPERATION"):
                kind = "icon"
        if kind:
            found.append({"node_id": layer["id"], "name": layer["name"], "kind": kind, "ref": ref, "look": ref if kind == "background" else design.look_of(layer),
                          "bounds": {"x": round(box["x"] - origin["x"], 1), "y": round(box["y"] - origin["y"], 1), "w": round(box["width"], 1), "h": round(box["height"], 1)}})
        if kind in (None, "background"):
            for c in inside:
                walk(c, False)

    walk(frame, True)
    return found


def collect(config: RepoConfig, layers: dict[str, dict], screens: list[str]) -> list[dict]:
    """Each asset once, with every place that shows it."""
    assets: dict[str, dict] = {}
    for sid in screens:
        node = config.screen(sid).figma_node
        frame = layers[region.base(node)]
        if region.parse(node):
            cut = region.cut(frame, node)
            if not cut:
                raise UserError(f"Khung của {sid} không còn nằm trong bản thiết kế. Chạy ui-match updates.")
            frame = cut.frame
        for a in find(frame):
            asset = assets.setdefault(a["look"], {k: a[k] for k in ("node_id", "name", "kind", "ref", "look")} | {"used_in": []})
            asset["used_in"].append({"screen_id": sid, "node_id": a["node_id"], "bounds_dp": a["bounds"]})
    return list(assets.values())


def name_of(asset: dict, used: set[str]) -> str:
    prefix = "ic" if asset["kind"] == "icon" else "img"
    plain = re.sub(rf"^({prefix}|icon|image|img)_+", "", start.slug(asset["name"].rpartition("/")[2] or asset["name"]))
    if not plain or figma.nameless(asset["name"]) or re.fullmatch(r"(vector|union|subtract|ellipse|rectangle|mask_group)(_\d+)?", plain):
        plain = f"{asset['used_in'][0]['screen_id']}_{asset['node_id'].replace(':', '_').replace(';', '_').lower()}"
    wanted = found = re.sub(r"[^a-z0-9_]", "_", f"{prefix}_{plain}")[:80]
    n = 2
    while found in used:
        found, n = f"{wanted}_{n}", n + 1
    return found


def export(store: Store, config: RepoConfig, client, screens: list[str], only: list[str] = (), scale: float = 2, listing: bool = False, png: bool = False) -> dict:
    """Downloads what is new or different. The index in the repository says what is there already."""
    key, index = config.figma_file, config.dir / "assets" / "index.json"
    known = {a["look"]: a for a in json.loads(index.read_text(encoding="utf-8"))["assets"]} if index.is_file() else {}
    client.know(key, design.kept_layers(store, key))
    bases = [region.base(config.screen(x).figma_node) for x in screens]
    layers = client.layers(key, bases)
    if gone := next((b for b in bases if b not in layers), None):
        raise UserError(f"Khung {gone} không còn trong Figma. Chạy ui-match updates.")
    found, used = collect(config, layers, screens), {a["name"] for a in known.values()}
    for a in found:
        a["layer"] = a["name"]
        a["old"] = known.get(a["look"])
        a["name"] = a["old"]["name"] if a["old"] else name_of(a, used)
        used.add(a["name"])
    if only:
        wanted = [a for a in found if {a["name"], a["layer"], a["node_id"], *(u["node_id"] for u in a["used_in"])} & set(only)]
        if missing := next((x for x in only if not any(x in (a["name"], a["layer"], a["node_id"], *(u["node_id"] for u in a["used_in"])) for a in wanted)), None):
            raise UserError(f"Không thấy biểu tượng hay ảnh “{missing}” trong các màn hình này.")
        found = wanted
    folder = index.parent
    def there(a: dict) -> bool:
        files = a["old"]["files"] if a["old"] else []
        return bool(files) and all((folder / f).is_file() for f in files) and not (png and f"{a['name']}.png" not in files)

    todo = [a for a in found if not there(a)]
    if not listing and todo:
        folder.mkdir(parents=True, exist_ok=True)
        icons = {a["node_id"]: a for a in todo if a["kind"] == "icon"}
        photos = {a["node_id"]: a for a in todo if a["kind"] == "picture"}
        files: dict[str, dict[str, bytes]] = defaultdict(dict)
        for node, data in (client.pictures(key, list(icons), "svg", 1) if icons else {}).items():
            files[node]["svg"] = data
            if vector := to_vector(data):
                files[node]["xml"] = vector.encode()
        flat = [*photos, *(icons if png else ())]
        for node, data in (client.pictures(key, flat, "png", scale) if flat else {}).items():
            files[node]["png"] = data
        behind = [a for a in todo if a["kind"] == "background"]
        for ref, data in (client.fills(key, [a["ref"] for a in behind]) if behind else {}).items():
            files[next(a["node_id"] for a in behind if a["ref"] == ref)][_format(data)] = data
        for a in todo:
            a["files"] = []
            for ext, data in files[a["node_id"]].items():
                (folder / f"{a['name']}.{ext}").write_bytes(data)
                a["files"].append(f"{a['name']}.{ext}")
            if not a["files"]:
                a["problem"] = "Figma không xuất được ảnh của lớp này."
    before = {look: [x for x in a.get("screens", []) if only or x not in screens] for look, a in known.items()}  # what is not on these screens any more goes away
    rows = []
    for a in found:
        files_ = a.get("files") if a in todo else a["old"]["files"]
        row = {"name": a["name"], "kind": a["kind"], "layer": a["layer"], "node_id": a["node_id"], "look": a["look"], "files": files_ or [], "used_in": a["used_in"]}
        row["put_in"] = None if not files_ else "drawable" if f"{a['name']}.xml" in files_ else "drawable-nodpi" if a["kind"] == "background" else f"drawable-{DENSITY.get(scale, 'nodpi')}" if f"{a['name']}.png" in files_ else None
        rows.append(row | {"state": "to_export" if listing and a in todo else "failed" if a.get("problem") else "new" if a in todo else "same"})
    if not listing:
        merged = {k: {**a, "screens": before[k]} for k, a in known.items()}
        merged |= {r["look"]: {k: r[k] for k in ("name", "kind", "layer", "node_id", "look", "files")} | {"screens": sorted({*before.get(r["look"], []), *(u["screen_id"] for u in r["used_in"])})}
                   for r in rows if r["files"]}
        write_if_changed(index, text_of({"schema_version": 1, "assets": sorted(merged.values(), key=lambda a: a["name"])}))
    return {"schema_version": 1, "folder": "ui-match/assets", "assets": rows}


def listed(config: RepoConfig, screen_id: str) -> list[dict]:
    """What was exported for a screen, for the page where a person reviews it."""
    try:
        rows = json.loads((config.dir / "assets" / "index.json").read_text(encoding="utf-8"))["assets"]
        found = [{**a, "file": next((f for f in a["files"] if not f.endswith(".xml")), None)} for a in rows if screen_id in a.get("screens", [])]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []
    return [a for a in found if a["file"] and FILE.fullmatch(a["file"]) and (config.dir / "assets" / a["file"]).is_file()]


def _format(data: bytes) -> str:
    return "png" if data[:4] == b"\x89PNG" else "webp" if data[8:12] == b"WEBP" else "gif" if data[:3] == b"GIF" else "jpg"


# ---- SVG -> Android vector drawable -----------------------------------------------------------------------

def _hex(color: str) -> str | None:
    named = {"white": "#FFFFFF", "black": "#000000", "red": "#FF0000", "blue": "#0000FF"}
    color = named.get(color, color)
    if re.fullmatch(r"#[0-9a-fA-F]{3}", color):
        color = "#" + "".join(c * 2 for c in color[1:])
    return color.upper() if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else None


def to_vector(svg: bytes) -> str | None:
    """None when it uses something that a vector drawable cannot show the same way: gradients, masks, filters, transforms."""
    try:
        root = ET.fromstring(svg)
    except ET.ParseError:
        return None
    size = [float(v) for v in (root.get("viewBox") or f"0 0 {root.get('width')} {root.get('height')}").split() if re.fullmatch(r"-?[\d.]+", v)]
    if len(size) != 4 or size[:2] != [0, 0] or min(size[2:]) <= 0:
        return None
    lines: list[str] = []

    def number(x: ET.Element, name: str, default: float = 0) -> float:
        return float(x.get(name, default))

    def outline(x: ET.Element, tag: str) -> str | None:
        if tag == "path":
            return x.get("d")
        if tag in ("circle", "ellipse"):
            cx, cy = number(x, "cx"), number(x, "cy")
            rx, ry = (number(x, "r"),) * 2 if tag == "circle" else (number(x, "rx"), number(x, "ry"))
            return f"M{cx - rx:g},{cy:g}a{rx:g},{ry:g} 0 1,0 {2 * rx:g},0a{rx:g},{ry:g} 0 1,0 {-2 * rx:g},0z"
        if tag == "rect":
            a, b, w, h = (number(x, k) for k in ("x", "y", "width", "height"))
            r = min(number(x, "rx", number(x, "ry")), w / 2, h / 2)
            if not r:
                return f"M{a:g},{b:g}h{w:g}v{h:g}h{-w:g}z"
            arc = f"a{r:g},{r:g} 0 0,1 "
            return (f"M{a + r:g},{b:g}h{w - 2 * r:g}{arc}{r:g},{r:g}v{h - 2 * r:g}{arc}{-r:g},{r:g}h{2 * r - w:g}{arc}{-r:g},{-r:g}v{2 * r - h:g}{arc}{r:g},{-r:g}z")
        if tag == "line":
            return f"M{number(x, 'x1'):g},{number(x, 'y1'):g}L{number(x, 'x2'):g},{number(x, 'y2'):g}"
        return None

    whole = set()  # Figma cuts every frame to its own size: that changes nothing
    for clip in root.iter("{http://www.w3.org/2000/svg}clipPath"):
        inside = list(clip)
        if len(inside) == 1 and inside[0].tag.endswith("rect") and [number(inside[0], k) for k in ("x", "y", "width", "height")] == size and not inside[0].get("transform") and not inside[0].get("rx"):
            whole.add(f"url(#{clip.get('id')})")

    def walk(x: ET.Element, given: dict) -> bool:
        tag = x.tag.rpartition("}")[2]
        if tag in ("defs", "title", "desc"):
            return True
        if x.get("transform") or x.get("mask") or x.get("filter") or x.get("style") or x.get("clip-path") and x.get("clip-path") not in whole:
            return False
        opacity = given.get("opacity", 1.0) * number(x, "opacity", 1)
        if tag in ("svg", "g") and number(x, "opacity", 1) != 1 and len(list(x)) > 1:
            return False  # parts that overlap would shine through each other
        have = {**given, **{k: v for k, v in x.attrib.items() if k in ("fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "fill-rule", "fill-opacity", "stroke-opacity", "stroke-dasharray")}, "opacity": opacity}
        if tag in ("svg", "g"):
            return all(walk(c, have) for c in x)
        path = outline(x, tag)
        if not path or have.get("stroke-dasharray"):
            return False
        said = [f'android:pathData="{path}"']
        for paint, default in (("fill", "black"), ("stroke", "none")):
            value = have.get(paint, default)
            if value == "none":
                continue
            if not (color := _hex(value)):
                return False
            said.append(f'android:{paint}Color="{color}"')
            if (alpha := float(have.get(f"{paint}-opacity", 1)) * opacity) < 1:
                said.append(f'android:{paint}Alpha="{alpha:g}"')
        if have.get("stroke", "none") != "none":
            said.append(f'android:strokeWidth="{have.get("stroke-width", "1")}"')
            said += [f'android:{b}="{have[a]}"' for a, b in (("stroke-linecap", "strokeLineCap"), ("stroke-linejoin", "strokeLineJoin")) if a in have]
        if have.get("fill-rule") == "evenodd":
            said.append('android:fillType="evenOdd"')
        lines.append("    <path\n" + "\n".join(f"        {a}" for a in said) + " />\n")
        return True

    try:
        if not walk(root, {}) or not lines:
            return None
    except ValueError:  # a length with a unit
        return None
    w, h = size[2:]
    return (f'<vector xmlns:android="http://schemas.android.com/apk/res/android"\n    android:width="{w:g}dp"\n    android:height="{h:g}dp"\n'
            f'    android:viewportWidth="{w:g}"\n    android:viewportHeight="{h:g}">\n' + "".join(lines) + "</vector>\n")
