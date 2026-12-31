"""Pairs design elements with captured elements (plan 6.2)."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

SURE, LIKELY, NONE = "sure", "likely", "none"


@dataclass
class Pair:
    design: dict
    capture: dict | None
    method: str
    confidence: str
    confirmed: bool = False
    # A pair that is only a guess is shown on the Mapping page but never compared.
    comparable: bool = True


def normalize_text(text: str | None) -> str | None:
    if text is None:
        return None
    return " ".join(text.replace("\u00a0", " ").replace("\u2028", "\n").split())


def owner(element_id: str) -> str | None:
    """`category_comfort/text_1` -> `category_comfort`; None for a tagged element."""
    return element_id.rsplit("/text_", 1)[0] if "/text_" in element_id else None


def _overlap(a: dict, b: dict) -> float:
    w = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
    h = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    return inter / (a["w"] * a["h"] + b["w"] * b["h"] - inter)


def untagged(d: dict, free: list[dict]) -> dict | None:
    """The text of a design element that has no counterpart, when the device shows it without a tag of its own: the
    only one there is, or the one inside the box where the element should be."""
    text = normalize_text(d["text"])
    if not text or owner(d["id"]):
        return None
    found = [c for c in free if owner(c["id"]) and normalize_text(c["text"]) == text]
    if len(found) == 1:
        return found[0]
    b = d["bounds_dp"]
    inside = [c for c in found if b["x"] <= c["bounds_dp"]["x"] + c["bounds_dp"]["w"] / 2 <= b["x"] + b["w"]
              and b["y"] <= c["bounds_dp"]["y"] + c["bounds_dp"]["h"] / 2 <= b["y"] + b["h"]]
    return inside[0] if len(inside) == 1 else None


def match(design: list[dict], capture: list[dict], saved: dict[str, dict] | None = None,
          generated: dict[str, str] | None = None) -> tuple[list[Pair], list[dict]]:
    """Returns one Pair per design element, and the captured elements left over.

    `generated`: Figma node id -> tag, from the lock file.
    `saved`: design element id -> {"capture_id": str | None}, confirmed by a person.
    """
    saved, generated = saved or {}, generated or {}
    by_id = {e["id"]: e for e in capture}
    free = dict(by_id)
    pairs: dict[str, Pair] = {}

    def take(d: dict, c: dict | None, method: str, confidence: str, **kw) -> None:
        pairs[d["id"]] = Pair(d, c, method, confidence, **kw)
        if c:
            free.pop(c["id"], None)

    def rest() -> list[dict]:
        return [d for d in design if d["id"] not in pairs]

    for d in design:
        choice = saved.get(d["id"])
        tag = generated.get(d.get("node_id"))
        # A person can point a generated tag at an old one, so an explicit choice goes first.
        if choice and choice.get("capture_id") and choice["capture_id"] != tag:
            c = free.get(choice["capture_id"])
            take(d, c, "Người dùng đã xác nhận" if c else "Đã xác nhận nhưng không còn trên thiết bị",
                 SURE if c else NONE, confirmed=True)
        elif tag and tag in free:
            take(d, free[tag], "Thẻ được sinh từ Figma", SURE, confirmed=bool(choice))
        elif choice and choice.get("capture_id") is None:
            take(d, None, "Đã xác nhận là không có trên thiết bị", NONE, confirmed=True)

    for d in rest():
        if owner(d["id"]) is None and d["id"] in free:
            take(d, free[d["id"]], "Thẻ trùng tên lớp", SURE)

    # Texts under the same tagged owner, in the same order, when both sides have as many of them.
    count_d = Counter(owner(e["id"]) for e in design)
    count_c = Counter(owner(e["id"]) for e in capture)
    for d in rest():
        o = owner(d["id"])
        if o and o != "root" and count_d[o] == count_c[o] and d["id"] in free:
            take(d, free[d["id"]], f"Chữ cùng vị trí trong {o}", SURE)

    tags_d = {e["id"] for e in design if owner(e["id"]) is None}
    text_d = Counter(normalize_text(e["text"]) for e in design)
    text_c = Counter(normalize_text(e["text"]) for e in capture)
    for d in rest():
        text = normalize_text(d["text"])
        if not text or text_d[text] != 1 or text_c[text] != 1:
            continue
        c = next((e for e in free.values() if normalize_text(e["text"]) == text), None)
        if c is None:
            continue
        od, oc = owner(d["id"]), owner(c["id"])
        # A tagged element is a container; its bounds say nothing about a bare text, and vice versa.
        if (od is None) != (oc is None):
            continue
        # The same text inside two different known components is not the same element.
        if od in by_id and oc in tags_d and od != oc:
            continue
        take(d, c, "Nội dung chữ trùng và duy nhất", SURE)

    for d in rest():
        best = max(((_overlap(d["bounds_dp"], c["bounds_dp"]), c["id"]) for c in free.values()
                    if (c["text"] is None) == (d["text"] is None)), default=(0, None))
        if best[0] >= 0.3:
            take(d, free[best[1]], "Vị trí và kích thước gần nhau", LIKELY, comparable=False)
        else:
            take(d, None, "Không tìm thấy", NONE, comparable=False)

    return [pairs[d["id"]] for d in design], list(free.values())
