"""Turns a tree of nodes (Figma layers, uiautomator nodes) into the flat element list of the data
contract. UiMatchCapture.kt follows the same rules on the device, so ids line up on both sides:

- a tagged node is an element named after its tag;
- a tagged node that holds exactly one untagged text carries that text itself (button and label);
- any other text is named after its closest tagged ancestor: `category_comfort/text_1`.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

COMPONENT = "ui_component"  # the frame of a component, and the composable that is shown for it


@dataclass
class Node:
    bounds: dict  # x, y, w, h
    tag: str | None = None
    text: str | None = None
    text_style: dict | None = None
    visible: bool = True
    extra: dict = field(default_factory=dict)
    children: list["Node"] = field(default_factory=list)


def untagged_texts(node: Node) -> list[Node]:
    found = []
    for child in node.children:
        if child.tag is not None:
            continue
        found += [child] if child.text is not None else untagged_texts(child)
    return found


def flatten(root: Node, unique: Callable[[str, Counter], str] | None = None) -> list[dict]:
    seen: Counter = Counter()
    text_count: Counter = Counter()
    elements: list[dict] = []

    def name(tag: str) -> str:
        if unique:
            return unique(tag, seen)
        seen[tag] += 1
        return tag if seen[tag] == 1 else f"{tag}#{seen[tag]}"

    def add(element_id: str, node: Node, label: Node | None) -> None:
        elements.append({
            "id": element_id, **node.extra,
            "text": label.text if label else None,
            "bounds_dp": node.bounds,
            "text_style": label.text_style if label else None,
        })

    def visit(node: Node, owner: str, owner_has_text: bool) -> None:
        if node.tag is not None:
            texts = untagged_texts(node)
            label = node if node.text is not None else texts[0] if len(texts) == 1 else None
            if node.visible:
                add(name(node.tag), node, label)
            owner, owner_has_text = node.tag, label is not None
        elif node.text is not None and not owner_has_text:
            text_count[owner] += 1
            if node.visible:
                add(f"{owner}/text_{text_count[owner]}", node, node)
        for child in node.children:
            visit(child, owner, owner_has_text)

    visit(root, "root", False)
    return elements
