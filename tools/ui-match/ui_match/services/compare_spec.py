"""Compares measured values element by element (plan 6.3 and 6.5)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace

import numpy as np
from skimage.color import deltaE_ciede2000, rgb2lab

from .matching import Pair, normalize_text, untagged

DEFAULT_THRESHOLDS = {
    "position_dp": 2.0, "size_dp": 2.0, "text_size_dp": 4.0, "delta_e": 2.0, "font_size_sp": 0.5,
    "radius_dp": 2.0,  # 0 turns the check off
    "medium_dp": 4.0, "high_dp": 8.0, "pass_percent": 95.0,
    "alike_percent": 95.0,  # of the image of one element; 0 turns the check off
    # Images only (compare_image.py)
    "cell_ssim": 0.75, "cell_delta_e": 5.0,
}

CHECK_TEXT = {
    "presence": "có mặt", "tag": "testTag", "x": "vị trí x", "y": "vị trí y", "w": "chiều rộng", "h": "chiều cao",
    "text": "nội dung chữ", "text_color": "màu chữ", "bg_color": "màu nền", "radius": "bo góc",
    "font_size": "cỡ chữ", "font_weight": "độ đậm chữ", "image": "hình ảnh", "region": "vùng khác nhau", "all": "tất cả",
}

# A bar, such as a slider, is at least this many times as wide as it is high.
BAR_RATIO = 5


@dataclass
class Finding:
    """Plan section 9, plus what the report needs to draw it."""
    element_id: str
    check: str
    severity: str
    expected: object
    actual: object
    unit: str | None = None
    design_bounds: dict | None = None
    device_bounds: dict | None = None
    weight: int = 1  # how many criteria (or image cells) it stands for


@dataclass
class Result:
    kind: str  # "spec" or "image": the two percentages are not comparable
    passed: int = 0
    total: int = 0
    not_checked: list[dict] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    good: list[dict] = field(default_factory=list)  # elements that passed every check, for the report
    alike: dict[str, float] = field(default_factory=dict)  # element id -> % of its image that is the same

    def as_dict(self) -> dict:
        return asdict(self)


def percent(passed: int, total: int) -> float:
    """Rounded down, so 100% always means that everything passed."""
    return int(1000 * passed / total) / 10 if total else 0.0


def parse_color(value: str | None) -> tuple[tuple[int, int, int], float] | None:
    """`#RRGGBB` or `#AARRGGBB` -> rgb, alpha."""
    if not value:
        return None
    h = value.lstrip("#")
    alpha = 1.0
    if len(h) == 8:
        alpha, h = int(h[:2], 16) / 255, h[2:]
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)), alpha


def delta_e(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    lab = rgb2lab(np.array([[a, b]], dtype=np.uint8))
    return float(deltaE_ciede2000(lab[0, 0], lab[0, 1]))


def limits(saved: dict) -> dict:
    """Projects made before a threshold existed get its default."""
    return {**DEFAULT_THRESHOLDS, **saved}


def severity_of_offset(offset: float, thresholds: dict) -> str:
    if abs(offset) > thresholds["high_dp"]:
        return "high"
    return "medium" if abs(offset) > thresholds["medium_dp"] else "low"


def is_bare_text(element: dict) -> bool:
    """A text layer, not a button with a label: its box is about as tall as its lines."""
    size = (element.get("text_style") or {}).get("font_size_sp")
    if not element.get("text") or not size:
        return False
    if "/text_" in element["id"]:
        return True
    b = element["bounds_dp"]
    lines = max(1, round(len(element["text"]) * size * 0.55 / max(b["w"], 1) + 0.49))
    return b["h"] <= lines * size * 1.7


def compare(pairs: list[Pair], thresholds: dict, flags: dict[str, dict] | None = None,
            background=None, masked=None, image=None, corners=None, seen=None, free=()) -> Result:
    """`flags`: design id -> {required, ignored, dynamic}. `background(side, bounds)` samples the
    image and returns an rgb tuple, or None when the area has no single color. `masked(bounds)` says
    whether an element lies in a masked area. `image(pair, inside)` gives the % of the image of an element that is the
    same on both sides, without the elements inside it, or None when nothing is left of it.
    `corners(side, bounds)` measures the four corner radii in dp. `seen(side, element)` gives the bounds of what the image
    shows of an element. `free`: captured elements that belong to no pair."""
    flags, free = flags or {}, list(free)
    result = Result("spec")

    def skip(d: dict, check: str, reason: str) -> None:
        result.not_checked.append({"element_id": d["id"], "check": check, "reason": reason})

    for pair in pairs:
        d, c = pair.design, pair.capture
        flag = flags.get(d["id"], {})
        if flag.get("ignored") or (masked and masked(d["bounds_dp"])):
            continue
        if c is None and (flag.get("required") or pair.confirmed):
            result.total += 1
            if text := untagged(d, free):
                # It is there, but nothing can be measured. Just as serious: nobody knows whether it is right.
                free.remove(text)
                result.findings.append(Finding(d["id"], "tag", "high" if flag.get("required") else "medium",
                                               "có testTag", "có trên màn hình, chưa gắn testTag", None, d["bounds_dp"], text["bounds_dp"]))
                continue
            result.findings.append(Finding(d["id"], "presence", "high" if flag.get("required") else "medium",
                                           "có", "không có", None, d["bounds_dp"], None))
            continue
        if c is None or not pair.comparable:
            skip(d, "all", "Chưa ghép với thành phần nào trên thiết bị")
            continue

        def check(name: str, ok: bool, severity: str, expected, actual, unit=None) -> None:
            result.total += 1
            if ok:
                result.passed += 1
            else:
                result.findings.append(Finding(d["id"], name, severity, expected, actual, unit,
                                               d["bounds_dp"], c["bounds_dp"]))

        before, wrong = result.passed, len(result.findings)
        check("presence", True, "high", "có", "có")

        bare = is_bare_text(d)
        if seen and (visible := _visible(d, c, bare, thresholds, seen)):
            d, c = ({**e, "bounds_dp": b} for e, b in zip((d, c), visible))
        for axis in ("x", "y", "w", "h"):
            if axis == "w" and bare and flag.get("dynamic") and normalize_text(d["text"]) != normalize_text(c["text"]):
                continue  # another text has another width
            expected, actual = d["bounds_dp"][axis], c["bounds_dp"][axis]
            limit = thresholds["position_dp"] if axis in "xy" else thresholds["text_size_dp" if bare else "size_dp"]
            offset = actual - expected
            check(axis, abs(offset) <= limit + 1e-6, severity_of_offset(offset, thresholds), expected, actual, "dp")

        if d["text"] is not None and not flag.get("dynamic"):
            if c["text"] is None:
                skip(d, "text", "Không đọc được chữ trên thiết bị")
            else:
                check("text", normalize_text(d["text"]) == normalize_text(c["text"]), "high", d["text"], c["text"])

        if d["text"] is not None:
            _text_style(d, c, thresholds, check, lambda name, why: skip(d, name, why))

        if background and not bare:
            a, b = background("design", d["bounds_dp"]), background("device", c["bounds_dp"])
            if a is None or b is None:
                skip(d, "bg_color", "Nền không phải một màu")
            else:
                hexes = ["#%02X%02X%02X" % tuple(v) for v in (a, b)]
                check("bg_color", delta_e(a, b) <= thresholds["delta_e"], "high", *hexes)

        if corners and thresholds["radius_dp"] and not bare:
            measured = corners("design", d["bounds_dp"]) if d.get("radius_dp") is None else d["radius_dp"]
            both = [(a, b) for a, b in zip(measured, corners("device", c["bounds_dp"])) if a is not None and b is not None]
            if both:
                # All corners together are measured better than one. One alone counts when it is far off, such as a square one.
                a, b = (round(float(np.median(v)), 1) for v in zip(*both))
                worst = max(both, key=lambda v: abs(v[0] - v[1]))
                if abs(worst[0] - worst[1]) > max(8, 2 * thresholds["radius_dp"]):
                    a, b = worst
                severity = "low" if severity_of_offset(b - a, thresholds) == "low" else "medium"
                check("radius", abs(b - a) <= thresholds["radius_dp"] + 1e-6, severity, a, b, "dp")
            else:
                skip(d, "radius", "Ảnh quá nhỏ, hoặc viền ngoài không đủ rõ để đo bo góc")

        alike = image(replace(pair, design=d, capture=c), _inside(pair, pairs, flags)) if image and not flag.get("dynamic") else None
        if alike is not None:
            result.alike[d["id"]] = alike
            # An element that is too wide looks different for that reason. Where it stands does not matter.
            if thresholds["alike_percent"] and all(f.check in ("x", "y") for f in result.findings[wrong:]):
                # Of a text, only the font is left to differ. Of anything else, it is a wrong icon, picture or colour.
                check("image", alike >= thresholds["alike_percent"], "medium" if bare else "high", thresholds["alike_percent"], alike, "%")

        if len(result.findings) == wrong:
            result.good.append({"element_id": d["id"], "label": d["text"], "checks": result.passed - before,
                                "design_bounds": d["bounds_dp"], "device_bounds": c["bounds_dp"]})
    return result


def _visible(d: dict, c: dict, bare: bool, thresholds: dict, seen) -> tuple[dict, dict] | None:
    """The bounds to compare when the box of an element says more about how it was built than about how it looks:
    a text that fills its row on one side only, or a slider whose touch area is in the box on one side only."""
    a, b = d["bounds_dp"], c["bounds_dp"]
    if bare:
        axes, limit = "w", thresholds["text_size_dp"]
    elif d["text"] is None and all(v["w"] >= BAR_RATIO * v["h"] for v in (a, b)):
        axes, limit = "wh", thresholds["size_dp"]
    else:
        return None
    if all(abs(a[v] - b[v]) <= limit for v in axes):
        return None
    sides = seen("design", d), seen("device", c)
    if None in sides:
        return None
    room = [abs((a[v] - sides[0][v]) - (b[v] - sides[1][v])) for v in axes]
    if max(room) <= 2 * limit:
        return None  # both boxes fit equally well, so they can be compared
    if bare:
        return tuple({**box, "x": s["x"], "w": s["w"]} for box, s in zip((a, b), sides))
    return sides


def _inside(pair: Pair, pairs: list[Pair], flags: dict[str, dict]) -> list[Pair]:
    """The elements on top of this one that are judged on their own, or that a person left out."""
    def area(p: Pair) -> float:
        return p.design["bounds_dp"]["w"] * p.design["bounds_dp"]["h"]

    outer, found, me = pair.design["bounds_dp"], [], pairs.index(pair)
    for i, p in enumerate(pairs):
        b, flag = p.design["bounds_dp"], flags.get(p.design["id"], {})
        judged = p.capture is not None and p.comparable or flag.get("ignored") or flag.get("required")
        smaller = area(p) < area(pair) or area(p) == area(pair) and i > me
        if judged and smaller and b["x"] >= outer["x"] - 1 and b["y"] >= outer["y"] - 1 and \
                b["x"] + b["w"] <= outer["x"] + outer["w"] + 1 and b["y"] + b["h"] <= outer["y"] + outer["h"] + 1:
            found.append(p)
    return found


def _text_style(d: dict, c: dict, thresholds: dict, check, skip) -> None:
    ds, cs = d.get("text_style") or {}, c.get("text_style") or {}
    for name, key in (("font_size", "font_size_sp"), ("font_weight", "font_weight"), ("text_color", "color")):
        expected, actual = ds.get(key), cs.get(key)
        if expected is None or actual is None:
            skip(name, "Figma không có giá trị này" if expected is None else "Không lấy được từ thiết bị")
        elif name == "font_size":
            check(name, abs(expected - actual) <= thresholds["font_size_sp"] + 1e-6, "medium", expected, actual, "sp")
        elif name == "font_weight":
            check(name, expected == actual, "medium", expected, actual)
        else:
            (rgb_d, alpha_d), (rgb_c, alpha_c) = parse_color(expected), parse_color(actual)
            if abs(alpha_d - alpha_c) > 0.02:
                skip(name, "Độ trong suốt khác nhau, không so được màu")
            else:
                check(name, delta_e(rgb_d, rgb_c) <= thresholds["delta_e"], "high", expected, actual)
