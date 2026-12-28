"""Puts the findings of one screen together that most likely have one cause, so that the report shows one line for them.
Only for reading: the score, the severity and the review of each finding stay as they are."""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

from .matching import owner

# Elements that moved or grew by the same distance, give or take the rounding on both sides.
SAME_DP, CARRIED_DP = 2, 1.5
# Another font makes all texts a little wider or narrower. More than this has another reason.
FONT_TEXTS, FONT_RATIO, TEXT_LINE_DP = 3, 0.15, 36
STYLE = {"text", "font_size", "font_weight"}


@dataclass
class Cause:
    kind: str  # tag | font | numbers | together | element | single
    findings: list
    # For `together`: check, smallest and largest difference in dp, and whether it is measured inside their container.
    offsets: list[tuple[str, float, float, bool]] = field(default_factory=list)

    @property
    def elements(self) -> list[str]:
        return list(dict.fromkeys(f.element_id for f in self.findings))


def group(findings: list) -> list[Cause]:
    """Every finding is in exactly one cause. The order of the findings decides the order of the causes."""
    left = [f for f in findings if f.check != "region"]
    causes = [Cause("single", [f]) for f in findings if f.check == "region"]

    def take(kind: str, found: list, offsets=()) -> None:
        causes.append(Cause(kind, found, list(offsets)))
        used = {id(f) for f in found}
        left[:] = [f for f in left if id(f) not in used]

    if len(tags := [f for f in left if f.check == "tag"]) > 1:
        take("tag", tags)
    if len(font := _font(left)) >= FONT_TEXTS:
        take("font", font)
    if len(numbers := [f.element_id for f in left if f.check == "text" and _only_numbers(f)]) > 1:
        take("numbers", [f for f in left if f.element_id in numbers and f.check in ("text", "w")])
    # The box of a text with another size, weight or content is another one for that reason.
    styled = {f.element_id for f in left if f.check in STYLE}
    together: dict[frozenset, Cause] = {}
    for check in "xywh":
        for found, offset in _together([f for f in left if f.check == check and _number(f) and (check == "x" or f.element_id not in styled)], check):
            # The same elements that are also narrower: one line, not two.
            cause = together.setdefault(frozenset(f.element_id for f in found), Cause("together", []))
            cause.findings += found
            cause.offsets.append(offset)
    for cause in together.values():
        take("together", cause.findings, cause.offsets)
    elements = defaultdict(list)
    for f in left:
        elements[f.element_id].append(f)
    causes += [Cause("element" if len(found) > 1 else "single", found) for found in elements.values()]
    place = {id(f): n for n, f in enumerate(findings)}
    for cause in causes:
        cause.findings.sort(key=lambda f: place[id(f)])
    return sorted(causes, key=lambda c: place[id(c.findings[0])])


def _number(f) -> bool:
    return all(isinstance(v, (int, float)) for v in (f.expected, f.actual))


def _only_numbers(f) -> bool:
    """`6 guides` and `1 guide`: most likely sample data, not the UI."""
    a, b = (re.sub(r"\d+", "0", str(v)).strip().rstrip("s") for v in (f.expected, f.actual))
    return a == b and "0" in a


def _font(findings: list) -> list:
    """Texts that are all wider, or all narrower, by a few percent, while their content, size and weight are right."""
    styled = {f.element_id for f in findings if f.check in STYLE}
    found = {True: [], False: []}
    for f in findings:
        if f.check != "w" or not _number(f) or not f.expected or f.element_id in styled:
            continue
        line = f.label and f.design_bounds and f.design_bounds["h"] <= TEXT_LINE_DP
        if (owner(f.element_id) or line) and abs(f.actual / f.expected - 1) <= FONT_RATIO:
            found[f.actual > f.expected].append(f)
    return max(found.values(), key=len)


def _together(findings: list, check: str) -> list[tuple[list, tuple]]:
    """Neighbours (their names start with the same word) that are off by the same distance."""
    off = {f.element_id: f.actual - f.expected for f in findings}
    rows = defaultdict(list)
    for f in findings:
        inside, value = owner(f.element_id), off[f.element_id]
        inside = None if inside == "root" else inside
        name = (inside or f.element_id.split("/")[0]).split("_")[0]
        if inside is None or check in "wh":
            rows[name, inside is not None].append((value, f))
        elif inside in off and abs(value - off[inside]) <= CARRIED_DP:
            rows[name, False].append((value, f))  # its container moved, and took it along
        else:
            rows[name, True].append((value - off.get(inside, 0), f))
    result = []
    for (_, child), found in rows.items():
        found.sort(key=lambda v: v[0])
        while found:
            low = found[0][0]
            same = [v for v in found if v[0] - low <= SAME_DP and v[0] * low > 0]
            found = found[max(1, len(same)):]
            if len({f.element_id for _, f in same}) > 1:
                result.append(([f for _, f in same], (check, low, same[-1][0], child and check in "xy")))
    return result
