"""Turns stored results into what the templates show."""
from __future__ import annotations

from .i18n import language, t
from .services.compare_spec import CHECK_TEXT, delta_e, parse_color, percent

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
STATUS_TEXT = {"open": "Chưa duyệt", "bug": "Lỗi thật", "accepted": "Chấp nhận", "false_positive": "Báo nhầm"}
SETTLED = ("accepted", "false_positive")

DIRECTION = {"x": ("Lệch trái {}", "Lệch phải {}"), "y": ("Lệch lên {}", "Lệch xuống {}"),
             "w": ("Hẹp hơn {}", "Rộng hơn {}"), "h": ("Thấp hơn {}", "Cao hơn {}"),
             "radius": ("Bo ít hơn {}", "Bo nhiều hơn {}")}


def cause(kind: str, findings: list[dict], elements: list[str], offsets: list[tuple]) -> dict:
    """One line of the report. `findings` are views of findings."""
    n = len(elements)
    detail = ""
    if kind == "tag":
        title, detail = t(f"{n} phần tử chưa gắn testTag"), t("Có trên màn hình nhưng không đo được. Gắn testTag trong mã ứng dụng rồi chạy lại.")
    elif kind == "font":
        percents = sorted(abs(f["actual"] / f["expected"] - 1) * 100 for f in findings)
        narrow = findings[0]["actual"] < findings[0]["expected"]
        amount = number(round(percents[len(percents) // 2]))
        title = t(f"{n} chữ cùng hẹp hơn khoảng {amount}%" if narrow else f"{n} chữ cùng rộng hơn khoảng {amount}%")
        detail = t("Có thể do Figma và ứng dụng dùng font khác nhau.")
    elif kind == "numbers":
        title, detail = t(f"{n} chữ chỉ khác con số"), t("Có thể là dữ liệu mẫu. Nếu đúng vậy, đánh dấu chữ động trong Ghép thành phần.")
    elif kind == "together":
        title, parts = t(f"{n} phần tử lệch giống nhau"), []
        for check, low, high, inside in offsets:
            least, most = (number(round(v, 1)) for v in sorted((abs(low), abs(high))))
            text = t(DIRECTION[check][high > 0].format(f"{most}dp" if least == most else t(f"{least} đến {most}dp")))
            parts.append(t(f"{text} so với khung chứa nó") if inside else text)
        detail = ", ".join(parts)
    else:
        title = elements[0]
        detail = ", ".join(dict.fromkeys(f["check_text"] for f in findings))
    severity = min((f["severity"] for f in findings), key=SEVERITY_ORDER.get)
    return {"kind": kind, "title": title, "detail": detail, "severity": severity, "findings": findings, "elements": elements,
            "id": findings[0]["id"], "is_new": any(f["is_new"] for f in findings)}


def shape(width: float, height: float) -> str:
    """Displays in cars go from 5:3 to more than 10:1. A wide one needs the full width of the page,
    and a strip is also looked at zone by zone."""
    ratio = width / height if height and width >= 600 else 1  # a small part, such as a button, is not a display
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


def good(g: dict, width: float, height: float) -> dict:
    """An element that passed every check."""
    v = {**g, "design_box": box(g["design_bounds"], width, height), "device_box": box(g["device_bounds"], width, height)}
    return {**v, "area": around(v["design_box"], v["device_box"], width, height)}


def css(color: str | None) -> str | None:
    """`#AARRGGBB`, as Android writes it, is another color in a browser."""
    if not color:
        return None
    rgb, alpha = parse_color(color)
    return "rgb(%d %d %d / %g)" % (*rgb, alpha)


def around(a: dict | None, b: dict | None, width: float, height: float) -> dict | None:
    """The part of the images that shows one finding: the element on both sides and what is around it.
    Never narrower than 4:3 or wider than 3:1, so that every part is easy to look at."""
    boxes = [x for x in (a, b) if x]
    if not boxes:
        return None
    # Percent -> dp, because the proportions matter here.
    x0, y0 = min(x["x"] for x in boxes) * width / 100, min(x["y"] for x in boxes) * height / 100
    x1, y1 = max(x["x"] + x["w"] for x in boxes) * width / 100, max(x["y"] + x["h"] for x in boxes) * height / 100
    margin = max(24, 0.15 * max(x1 - x0, y1 - y0))
    w, h = max(x1 - x0 + 2 * margin, 200), max(y1 - y0 + 2 * margin, 80)
    w, h = min(max(w, h * 4 / 3), width), min(max(h, w / 3), height)
    x, y = (min(max((lo + hi - size) / 2, 0), full - size) for lo, hi, size, full in ((x0, x1, w, width), (y0, y1, h, height)))
    return {"x": round(x / width * 100, 3), "y": round(y / height * 100, 3), "w": round(w / width * 100, 3), "h": round(h / height * 100, 3),
            "ratio": round(w / h, 4)}


def score(kind: str, passed: int, total: int, not_checked: int) -> dict:
    p = percent(passed, total)
    return {"kind": kind, "percent": number(p), "passed": passed, "total": total, "not_checked": not_checked}


def finding(f: dict, n: int, width: float, height: float) -> dict:
    """`f` has the fields of compare_spec.Finding plus id, status, reviewer… of the database row."""
    v = {**f, "number": n, "check_text": t(CHECK_TEXT[f["check"]]), "settled": f["status"] in SETTLED,
         "status_text": t(STATUS_TEXT[f["status"]]), "is_color": f["check"].endswith("_color"),
         "design_box": box(f["design_bounds"], width, height), "device_box": box(f["device_bounds"], width, height),
         "delta_text": None, "alike": None}
    v["area"] = around(v["design_box"], v["device_box"], width, height)
    e, a, unit = f["expected"], f["actual"], f["unit"] or ""
    if f["check"] == "region":
        b = f["device_bounds"]
        v["expected_text"], v["actual_text"] = t("Như thiết kế"), t(f"Giống {number(a)}%")
        v["delta_text"] = f"{number(b['w'])} × {number(b['h'])} dp"
        return v
    if f["check"] == "image":
        v["expected_text"], v["actual_text"] = t(f"Giống từ {number(e)}%"), t(f"Giống {number(a)}%")
        return v
    if v["is_color"]:
        (rgb_e, _), (rgb_a, _) = parse_color(e), parse_color(a)
        v["expected_css"], v["actual_css"] = ("rgb(%d %d %d)" % c for c in (rgb_e, rgb_a))
        v["delta_text"] = f"ΔE {number(round(delta_e(rgb_e, rgb_a), 1))}"
    if isinstance(e, (int, float)) and isinstance(a, (int, float)):
        v["expected_text"], v["actual_text"] = f"{number(e)}{unit}", f"{number(a)}{unit}"
        less, more = DIRECTION.get(f["check"], ("Nhỏ hơn {}", "Lớn hơn {}"))
        v["delta_text"] = t((more if a > e else less).format(f"{number(abs(a - e))}{unit}"))
    else:
        v["expected_text"], v["actual_text"] = (f"“{x}”" if f["check"] == "text" else t(str(x)) for x in (e, a))
    return v
