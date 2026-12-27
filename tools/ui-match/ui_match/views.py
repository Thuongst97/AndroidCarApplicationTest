"""Turns stored results into what the templates show."""
from __future__ import annotations

from .i18n import language, t
from .services.compare_spec import CHECK_TEXT, delta_e, parse_color, percent

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
STATUS_TEXT = {"open": "Chưa duyệt", "bug": "Lỗi thật", "accepted": "Chấp nhận", "false_positive": "Báo nhầm"}
SETTLED = ("accepted", "false_positive")


def shape(width: float, height: float) -> str:
    """Displays in cars go from 5:3 to more than 10:1. A wide one needs the full width of the page,
    and a strip is also looked at zone by zone."""
    ratio = width / height if height else 1
    return "strip" if ratio >= 3.5 else "wide" if ratio >= 2.2 else ""


def number(value: float) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text if language() == "en" else text.replace(".", ",")


def box(bounds: dict | None, width: float, height: float) -> dict | None:
    """dp -> percent of the image, cut at its edges."""
    if not bounds:
        return None
    x0, x1 = (min(max(v / width * 100, 0), 100) for v in (bounds["x"], bounds["x"] + bounds["w"]))
    y0, y1 = (min(max(v / height * 100, 0), 100) for v in (bounds["y"], bounds["y"] + bounds["h"]))
    if x1 <= x0 or y1 <= y0:
        return None
    return {"x": round(x0, 3), "y": round(y0, 3), "w": round(x1 - x0, 3), "h": round(y1 - y0, 3)}


def score(kind: str, passed: int, total: int, not_checked: int) -> dict:
    p = percent(passed, total)
    return {"kind": kind, "percent": number(p), "passed": passed, "total": total, "not_checked": not_checked}


def finding(f: dict, n: int, width: float, height: float) -> dict:
    """`f` has the fields of compare_spec.Finding plus id, status, reviewer… of the database row."""
    v = {**f, "number": n, "check_text": t(CHECK_TEXT[f["check"]]), "settled": f["status"] in SETTLED,
         "status_text": t(STATUS_TEXT[f["status"]]), "is_color": f["check"].endswith("_color"),
         "design_box": box(f["design_bounds"], width, height), "device_box": box(f["device_bounds"], width, height),
         "delta_text": None, "ruler": None}
    e, a, unit = f["expected"], f["actual"], f["unit"] or ""
    if f["check"] == "region":
        b = f["device_bounds"]
        v["expected_text"], v["actual_text"] = t("Như thiết kế"), t(f"Giống {number(a)}%")
        v["delta_text"] = f"{number(b['w'])} × {number(b['h'])} dp"
        return v
    if v["is_color"]:
        (rgb_e, _), (rgb_a, _) = parse_color(e), parse_color(a)
        v["expected_css"], v["actual_css"] = ("rgb(%d %d %d)" % c for c in (rgb_e, rgb_a))
        v["delta_text"] = f"ΔE {number(round(delta_e(rgb_e, rgb_a), 1))}"
    if isinstance(e, (int, float)) and isinstance(a, (int, float)):
        v["expected_text"], v["actual_text"] = f"{number(e)}{unit}", f"{number(a)}{unit}"
        v["delta_text"] = f"{'+' if a > e else '−'}{number(abs(a - e))}{unit}"
        if unit == "dp":
            v["ruler"] = _ruler(e, a)
    else:
        v["expected_text"], v["actual_text"] = (f"“{x}”" if f["check"] == "text" else t(str(x)) for x in (e, a))
    return v


def _ruler(expected: float, actual: float) -> dict:
    """Both values on one scale. The scale is the same for every finding: 40dp wide, more if needed."""
    span = max(40.0, abs(actual - expected) * 1.6)
    start = (expected + actual) / 2 - span / 2
    e, a = ((v - start) / span * 100 for v in (expected, actual))
    return {"expected": round(e, 2), "actual": round(a, 2), "left": round(min(e, a), 2), "width": round(abs(e - a), 2)}
