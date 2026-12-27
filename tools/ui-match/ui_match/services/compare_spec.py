"""Compares measured values element by element (plan 6.3 and 6.5)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
from skimage.color import deltaE_ciede2000, rgb2lab

from .matching import Pair, normalize_text

DEFAULT_THRESHOLDS = {
    "position_dp": 2.0, "size_dp": 2.0, "text_size_dp": 4.0, "delta_e": 2.0, "font_size_sp": 0.5,
    "medium_dp": 4.0, "high_dp": 8.0, "pass_percent": 95.0,
    # Images only (compare_image.py)
    "cell_ssim": 0.75, "cell_delta_e": 5.0,
}

CHECK_TEXT = {
    "presence": "có mặt", "x": "vị trí x", "y": "vị trí y", "w": "chiều rộng", "h": "chiều cao",
    "text": "nội dung chữ", "text_color": "màu chữ", "bg_color": "màu nền",
    "font_size": "cỡ chữ", "font_weight": "độ đậm chữ", "region": "vùng khác nhau", "all": "tất cả",
}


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
            background=None, masked=None) -> Result:
    """`flags`: design id -> {required, ignored, dynamic}. `background(side, bounds)` samples the
    image and returns an rgb tuple, or None when the area has no single color. `masked(bounds)` says
    whether an element lies in a masked area."""
    flags = flags or {}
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
            result.findings.append(Finding(d["id"], "presence", "high" if flag.get("required") else "medium",
                                           "có", "không có", None, d["bounds_dp"], None))
            continue
        if c is None or not pair.comparable:
            skip(d, "all", "Chưa ghép với thành phần nào trên device")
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
        for axis in ("x", "y", "w", "h"):
            expected, actual = d["bounds_dp"][axis], c["bounds_dp"][axis]
            limit = thresholds["position_dp"] if axis in "xy" else thresholds["text_size_dp" if bare else "size_dp"]
            offset = actual - expected
            check(axis, abs(offset) <= limit + 1e-6, severity_of_offset(offset, thresholds), expected, actual, "dp")

        if d["text"] is not None and not flag.get("dynamic"):
            if c["text"] is None:
                skip(d, "text", "Không đọc được chữ trên device")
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
                check("bg_color", delta_e(a, b) <= thresholds["delta_e"], "medium", *hexes)

        if len(result.findings) == wrong:
            result.good.append({"element_id": d["id"], "label": d["text"], "checks": result.passed - before,
                                "design_bounds": d["bounds_dp"], "device_bounds": c["bounds_dp"]})
    return result


def _text_style(d: dict, c: dict, thresholds: dict, check, skip) -> None:
    ds, cs = d.get("text_style") or {}, c.get("text_style") or {}
    for name, key in (("font_size", "font_size_sp"), ("font_weight", "font_weight"), ("text_color", "color")):
        expected, actual = ds.get(key), cs.get(key)
        if expected is None or actual is None:
            skip(name, "Figma không có giá trị này" if expected is None else "Không lấy được từ device")
        elif name == "font_size":
            check(name, abs(expected - actual) <= thresholds["font_size_sp"] + 1e-6, "medium", expected, actual, "sp")
        elif name == "font_weight":
            check(name, expected == actual, "medium", expected, actual)
        else:
            (rgb_d, alpha_d), (rgb_c, alpha_c) = parse_color(expected), parse_color(actual)
            if abs(alpha_d - alpha_c) > 0.02:
                skip(name, "Độ trong suốt khác nhau, không so được màu")
            else:
                check(name, delta_e(rgb_d, rgb_c) <= thresholds["delta_e"], "medium", expected, actual)
