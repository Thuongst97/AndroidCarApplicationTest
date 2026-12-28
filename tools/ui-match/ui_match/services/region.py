"""A part of a Figma frame that a person drew on its picture.

Car makers often put a version table, titles, notes and many screens into one item, sometimes as one flat picture. Then no
layer is just the screen. A region names it instead: `12:34@100,200,960,360=1920x720` is what lies at x 100, y 200 in the
frame 12:34, drawn 960 wide and 360 high, and shown on a display of 1920x720. It is used wherever a node id is."""
from __future__ import annotations

import io
import re
from dataclasses import dataclass

from PIL import Image

NUMBER = r"\d{1,6}(?:\.\d{1,2})?"
SUFFIX = rf"@{NUMBER},{NUMBER},{NUMBER},{NUMBER}(?:=\d{{1,5}}x\d{{1,5}})?"
PIXELS = 32_000_000  # Figma makes a larger picture smaller
PARTS = 60  # layers to fetch one by one when the whole frame is too large for a sharp picture
LEEWAY = 2  # a layer may stick out this much


@dataclass(frozen=True)
class Region:
    node: str
    x: float
    y: float
    w: float
    h: float
    width: float  # on the display
    height: float


def parse(node_id: str) -> Region | None:
    if not re.fullmatch(rf"[\w:;-]+{SUFFIX}", node_id):
        return None
    node, _, rest = node_id.partition("@")
    place, _, size = rest.partition("=")
    x, y, w, h = map(float, place.split(","))
    width, height = map(float, size.split("x")) if size else (w, h)
    return Region(node, x, y, w, h, width, height) if min(w, h, width, height) >= 1 else None


def base(node_id: str) -> str:
    return node_id.partition("@")[0]


def _common(a: dict, b: dict) -> float:
    w = min(a["x"] + a["width"], b["x"] + b["width"]) - max(a["x"], b["x"])
    h = min(a["y"] + a["height"], b["y"] + b["height"]) - max(a["y"], b["y"])
    return w * h if w > 0 and h > 0 else 0


def _holds(outer: dict, inner: dict) -> bool:
    return (outer["x"] <= inner["x"] + LEEWAY and outer["y"] <= inner["y"] + LEEWAY and outer["x"] + outer["width"] >= inner["x"] + inner["width"] - LEEWAY
            and outer["y"] + outer["height"] >= inner["y"] + inner["height"] - LEEWAY)


def _seen(layer: dict) -> bool:
    return layer.get("visible", True) and bool(layer.get("absoluteBoundingBox")) and layer.get("opacity", 1) > 0


@dataclass
class Cut:
    """`frame`: like a frame of Figma, in the size of the display. The rest says how to get its picture."""
    frame: dict
    region: Region
    zone: dict
    source: str  # the smallest layer that shows all of the region
    source_box: dict
    parts: list[tuple[str, dict]]


def cut(top: dict, node_id: str) -> Cut | None:
    """None when the region is not on the frame any more."""
    region = parse(node_id)
    origin = top["absoluteBoundingBox"]
    zone = {"x": origin["x"] + region.x, "y": origin["y"] + region.y, "width": region.w, "height": region.h}
    if _common(zone, origin) < 0.5 * region.w * region.h:
        return None
    source = top
    while True:
        over = [c for c in source.get("children", []) if _seen(c) and _common(c["absoluteBoundingBox"], zone)]
        if len(over) != 1 or not _holds(over[0]["absoluteBoundingBox"], zone):
            break
        source = over[0]

    def inside(layer: dict, opacity: float) -> list[dict]:
        """The layers of the screen. A layer that reaches far out of it, such as the item that holds all screens, only counts for what is in it."""
        if not _seen(layer) or not (common := _common(box := layer["absoluteBoundingBox"], zone)):
            return []
        opacity *= layer.get("opacity", 1)
        if _holds(zone, box) or common > 0.6 * box["width"] * box["height"]:
            return [{**layer, "opacity": opacity}]
        return [x for c in layer.get("children", []) for x in inside(c, opacity)]

    layers = inside(top, 1)
    sx, sy = region.width / region.w, region.height / region.h

    def scaled(layer: dict) -> dict:
        new = dict(layer)
        if box := layer.get("absoluteBoundingBox"):
            new["absoluteBoundingBox"] = {"x": (box["x"] - zone["x"]) * sx, "y": (box["y"] - zone["y"]) * sy, "width": box["width"] * sx, "height": box["height"] * sy}
        if size := layer.get("style", {}).get("fontSize"):
            new["style"] = {**layer["style"], "fontSize": size * sy}
        if "cornerRadius" in layer:
            new["cornerRadius"] = layer["cornerRadius"] * sy
        if "rectangleCornerRadii" in layer:
            new["rectangleCornerRadii"] = [v * sy for v in layer["rectangleCornerRadii"]]
        new["children"] = [scaled(c) for c in layer.get("children", [])]
        return new

    frame = {"id": node_id, "name": top["name"], "type": "FRAME", "clipsContent": True,
             "absoluteBoundingBox": {"x": 0, "y": 0, "width": region.width, "height": region.height}, "children": [scaled(x) for x in layers]}
    return Cut(frame, region, zone, source["id"], source["absoluteBoundingBox"], [(x["id"], x["absoluteBoundingBox"]) for x in layers])


def scale_of(c: Cut, scale: float) -> float:
    """How much larger than drawn the picture must be, so that it has `scale` pixels for each unit of the display."""
    return min(4.0, max(0.01, scale * c.region.width / c.region.w))


def too_large(c: Cut, scale: float) -> bool:
    return c.source_box["width"] * c.source_box["height"] * scale_of(c, scale) ** 2 > PIXELS


def picture(c: Cut, whole: bytes, scale: float, parts: dict[str, bytes]) -> bytes:
    """Cuts the region out of the picture of its frame. `parts`: sharp pictures of its layers, painted on top."""
    want = round(c.region.width * scale), round(c.region.height * scale)
    with Image.open(io.BytesIO(whole)) as im:
        have = im.width / c.source_box["width"], im.height / c.source_box["height"]
        left, top = (c.zone["x"] - c.source_box["x"]) * have[0], (c.zone["y"] - c.source_box["y"]) * have[1]
        box = left, top, left + c.zone["width"] * have[0], top + c.zone["height"] * have[1]
        low = round(box[0]), round(box[1]), max(round(box[2]), round(box[0]) + 1), max(round(box[3]), round(box[1]) + 1)
        seen = im.crop(low).convert("RGBA")
    if parts:
        sx, sy = want[0] / c.region.w, want[1] / c.region.h
        sharp = Image.new("RGBA", want)
        for node, place in c.parts:
            if node in parts:
                with Image.open(io.BytesIO(parts[node])) as im:
                    size = max(1, round(place["width"] * sx)), max(1, round(place["height"] * sy))
                    layer = im.convert("RGBA")
                    layer = layer if layer.size == size else layer.resize(size, Image.Resampling.LANCZOS)
                at = round((place["x"] - c.zone["x"]) * sx), round((place["y"] - c.zone["y"]) * sy)
                full = Image.new("RGBA", want)
                full.paste(layer, at)
                sharp = Image.alpha_composite(sharp, full)
        seen = Image.alpha_composite(seen.resize(want, Image.Resampling.LANCZOS), sharp)
    elif seen.width >= want[0] * 0.98:  # a smaller one stays as it is: the page then says that it has little detail
        seen = seen if seen.size == want else seen.resize(want, Image.Resampling.LANCZOS)
    out = io.BytesIO()
    seen.save(out, "PNG")
    return out.getvalue()
