"""Turns the device tree and the screenshot into something a model can read.

Every useful element gets a number. The model taps "element 12", so no locator is written
down anywhere and a changed layout or xpath does not matter.
"""
from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat

BOUNDS = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")
ACTIONS = {"clickable", "long-clickable", "editable", "checked", "not checked"}
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
MAX_ELEMENTS = 150
MAX_LABEL = 120


@dataclass
class Element:
    text: str = ""
    desc: str = ""
    id: str = ""
    cls: str = ""
    package: str = ""
    window: str = ""
    bounds: tuple[int, int, int, int] = (0, 0, 0, 0)
    flags: tuple[str, ...] = ()
    label: str = ""  # own text and description, or the texts inside a button
    number: int = 0
    near: str = ""   # texts beside it, for an element without a name or with twins
    icon: str = ""   # letter of its picture, for an element without a name
    alike: str = ""  # "2 of 5 in this column" when several elements look the same in the device tree

    @property
    def center(self) -> tuple[int, int]:
        x1, y1, x2, y2 = self.bounds
        return (x1 + x2) // 2, (y1 + y2) // 2

    def is_called(self, name: str) -> bool:
        name, names = _simple(name), [self.label, self.id.rsplit("/", 1)[-1], *self.near.split(" | ")]
        # A model may copy a part of the line, or write "delete button of Profile1". That is not Profile10.
        return _has_words(_simple(str(self)), name) or any(_has_words(name, _simple(n)) for n in names)

    def as_dict(self) -> dict:
        x, y = self.center
        return {"text": self.text, "description": self.desc, "label": self.label, "id": self.id,
                "class": self.cls, "package": self.package, "bounds": list(self.bounds), "x": x, "y": y,
                "states": list(self.flags), "near": self.near}

    def __str__(self) -> str:
        return " ".join(filter(None, [self.cls.rsplit(".", 1)[-1] or "Element", f'"{self.label}"' if self.label else "",
                                      f"id={self.id.rsplit('/', 1)[-1]}" if self.id else "",
                                      f"icon {self.icon}" if self.icon else "",
                                      f'beside "{self.near}"' if self.near else "",
                                      f"({self.alike})" if self.alike else ""]))


def parse_tree(xml: str, width: int, height: int, display: int = 0) -> list[Element]:
    """Reads the formats of uiautomator, uiautomator with --windows, uiautomator2 and Appium."""
    # Some builds put characters into texts that XML does not allow.
    xml = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]|&#(?:[0-8]|1[1-24-9]|2\d|3[01]);", "", xml.strip())
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as e:
        raise ValueError(f"The device tree is not valid XML: {e}") from None
    if root.tag == "displays":
        for node in root.findall("display"):
            if node.get("id") == str(display):
                root = node
                break
        else:
            return []
    elements: list[Element] = []
    _walk(root, (0, 0, width, height), "", elements)
    for number, element in enumerate(elements, 1):
        element.number = number
    _tell_apart(elements)
    return elements


def _tell_apart(elements: list[Element]) -> None:
    """A person knows which of five delete icons is meant from the text in the same row.

    Works with positions and not with the parents in the tree, because Compose and many custom
    views have no container for a row.
    """
    groups: dict[tuple, list[Element]] = {}
    for e in elements:
        if ACTIONS & set(e.flags):
            groups.setdefault((e.window, e.cls, e.id, e.label), []).append(e)
    texts = [e for e in elements if e.label and not ACTIONS & set(e.flags)]
    for (_, _, _, label), group in groups.items():
        for e in group:
            if len(group) > 1:
                # Edit and delete icons differ only in the picture, so count each column alone.
                column = [t for t in group if t.bounds[0] <= e.center[0] < t.bounds[2]]
                where = " in this column" if len(column) > 1 else ""
                same = sorted(column if where else group, key=lambda t: (t.bounds[1], t.bounds[0]))
                e.alike = f"{next(i for i, t in enumerate(same, 1) if t is e)} of {len(same)}{where}"
            if label and len(group) == 1:
                continue
            x, y = e.center
            rows = [t for t in elements if t.label and t is not e and ACTIONS & set(t.flags) and _inside(e.bounds, t.bounds)]
            row = [t for t in texts + rows if t.window == e.window and t.bounds[1] <= y < t.bounds[3]
                   and not _inside(t.bounds, e.bounds)]
            row.sort(key=lambda t: max(t.bounds[0] - x, x - t.bounds[2], 0))
            e.near = " | ".join(dict.fromkeys(t.label for t in row[:2]))


def _inside(inner, outer) -> bool:
    return (inner[0] >= outer[0] and inner[1] >= outer[1] and inner[2] <= outer[2] and inner[3] <= outer[3])


def _walk(node, area, window, out: list[Element]) -> None:
    if node.tag == "window":
        window = node.get("title") or node.get("package") or ""
    if node.get("visible-to-user") == "false" or node.get("displayed") == "false":
        return
    match = BOUNDS.fullmatch(node.get("bounds", ""))
    if match and node.tag not in ("window", "display"):
        x1, y1, x2, y2 = map(int, match.groups())
        # A part outside the parent or the screen cannot be seen or tapped.
        box = (max(x1, area[0]), max(y1, area[1]), min(x2, area[2]), min(y2, area[3]))
        if box[0] >= box[2] or box[1] >= box[3]:
            return
        area = box
        element = _element(node, box, window)
        if element:
            out.append(element)
    for child in node:
        _walk(child, area, window, out)


def _on(node, name: str) -> bool:
    return node.get(name) == "true"


def _acts(node) -> bool:
    return (any(_on(node, n) for n in ("clickable", "long-clickable", "checkable", "scrollable"))
            or node.get("class", node.tag).endswith("EditText"))


def _element(node, box, window) -> Element | None:
    text, desc = (node.get("text") or "").strip(), (node.get("content-desc") or "").strip()
    cls = node.get("class") or node.tag
    own = " | ".join(dict.fromkeys(filter(None, (desc, text))))
    acts = _acts(node)
    if not own and not acts:
        return None
    flags = [word for name, word in (("clickable", "clickable"), ("long-clickable", "long-clickable"),
                                     ("scrollable", "scrollable"), ("selected", "selected"), ("focused", "focused"),
                                     ("password", "password")) if _on(node, name)]
    if _on(node, "checkable"):
        flags.append("checked" if _on(node, "checked") else "not checked")
    if node.get("enabled") == "false":
        flags.append("disabled")
    if cls.endswith("EditText"):
        flags.append("editable")
    label = own
    if not own and _on(node, "clickable"):
        label = " | ".join(dict.fromkeys(_inner_labels(node)))
    if len(label) > MAX_LABEL:
        label = label[:MAX_LABEL] + "…"
    return Element(text=text, desc=desc, id=node.get("resource-id") or "", cls=cls, package=node.get("package") or "",
                   window=window, bounds=box, flags=tuple(flags), label=label)


def _inner_labels(node):
    for child in node:
        if _acts(child):
            continue
        for name in ("content-desc", "text"):
            if (child.get(name) or "").strip():
                yield child.get(name).strip()
        yield from _inner_labels(child)


@dataclass
class Screen:
    """One look at the device.

    coordinates: "image" when the model gives positions in pixels of the picture it gets,
    "1000" when it always counts from 0 to 1000 (Qwen3-VL, Gemini).
    """
    image: Image.Image
    elements: list[Element] = field(default_factory=list)
    tree_error: str = ""
    max_side: int = 1280
    coordinates: str = "image"
    icons: dict[str, Image.Image] = field(default_factory=dict)  # letter -> picture

    def __post_init__(self):
        self._find_icons()

    def _find_icons(self) -> None:
        """Elements without a name that look the same get the same letter."""
        width, height = self.image.size
        known: list[tuple[str, Image.Image]] = []
        for e in self.elements[:MAX_ELEMENTS]:
            w, h = e.bounds[2] - e.bounds[0], e.bounds[3] - e.bounds[1]
            if e.label or not ACTIONS & set(e.flags) or w * h > width * height / 16 or min(w, h) < 4:
                continue
            picture = self.image.crop(e.bounds)
            small = picture.resize((32, 32))
            e.icon = next((letter for letter, other in known if _same_picture(small, other)), "")
            if not e.icon and len(known) < len(LETTERS):
                e.icon = LETTERS[len(known)]
                known.append((e.icon, small))
                self.icons[e.icon] = picture

    @property
    def size(self) -> tuple[int, int]:
        """The size of the coordinate system that the model uses."""
        if self.coordinates == "1000":
            return 1000, 1000
        w, h = self.image.size
        scale = min(1.0, self.max_side / max(w, h))
        return round(w * scale), round(h * scale)

    def to_device(self, x: float, y: float) -> tuple[int, int]:
        width, height = self.size
        if not (0 <= x <= width and 0 <= y <= height):
            raise ValueError(f"({x:g}, {y:g}) is outside the screen, which is {width} x {height}")
        w, h = self.image.size
        return min(w - 1, round(x * w / width)), min(h - 1, round(y * h / height))

    def from_device(self, x: float, y: float) -> tuple[int, int]:
        (w, h), (width, height) = self.image.size, self.size
        return round(x * width / w), round(y * height / h)

    def element(self, number: int) -> Element:
        if not 1 <= number <= len(self.elements):
            raise ValueError(f"There is no element {number} on this screen")
        return self.elements[number - 1]

    def describe(self) -> str:
        width, height = self.size
        lines = [f"Screen {width} x {height}."]
        if self.tree_error:
            lines.append(f"There is no element list ({self.tree_error}). Use the picture and tap_xy.")
        elif not self.elements:
            lines.append("The device tree is empty. Use the picture and tap_xy.")
        window = None
        for e in self.elements[:MAX_ELEMENTS]:
            if (e.window, e.package) != window:
                window = (e.window, e.package)
                lines.append("Window " + (f'"{e.window}" ' if e.window else "") + f"({e.package or 'unknown app'}):")
            x, y = self.from_device(*e.center)
            state = f" [{', '.join(e.flags)}]" if e.flags else ""
            lines.append(f"  {e.number}: {e}{state} at {x},{y}")
        if len(self.elements) > MAX_ELEMENTS:
            lines.append(f"  … {len(self.elements) - MAX_ELEMENTS} more elements are not listed")
        return "\n".join(lines)

    def icon_sheet(self) -> bytes | None:
        """Icons without a name, enlarged, because they are tiny in the picture of the screen."""
        if not self.icons:
            return None
        columns, tile = min(8, len(self.icons)), 128
        rows = -(-len(self.icons) // columns)
        sheet = Image.new("RGB", (columns * tile, rows * (tile + 24)), "white")
        draw, font = ImageDraw.Draw(sheet), ImageFont.load_default(18)
        for index, (letter, icon) in enumerate(self.icons.items()):
            x, y = index % columns * tile, index // columns * (tile + 24)
            scale = (tile - 8) / max(icon.size)
            big = icon.resize((max(1, round(icon.width * scale)), max(1, round(icon.height * scale))))
            sheet.paste(big, (x + (tile - big.width) // 2, y + 24 + (tile - big.height) // 2))
            draw.text((x + 6, y + 1), f"icon {letter}", fill="black", font=font)
        out = io.BytesIO()
        sheet.save(out, "JPEG", quality=85)
        return out.getvalue()

    def signature(self) -> tuple:
        """Equal for two looks at an unchanged screen. A small picture also notices drawn content."""
        tree = tuple((e.label, e.bounds, e.flags) for e in self.elements)
        return tree, self.image.convert("L").resize((64, 64)).tobytes()

    def shows(self, text: str) -> bool:
        wanted = _simple(text)
        return bool(wanted) and any(
            wanted in _simple(part) for e in self.elements for part in (e.text, e.desc, e.label))

    def jpeg(self, marks: bool = True) -> bytes:
        """The picture for the model, with the element numbers drawn on it."""
        w, h = self.image.size
        scale = min(1.0, self.max_side / max(w, h))
        picture = self.image.resize((round(w * scale), round(h * scale))) if scale < 1 else self.image.copy()
        if marks:
            draw, big, small = ImageDraw.Draw(picture), ImageFont.load_default(13), ImageFont.load_default(10)
            for e in self.elements[:MAX_ELEMENTS]:
                if not ACTIONS & set(e.flags):
                    continue
                x1, y1, x2, y2 = (round(v * scale) for v in e.bounds)
                draw.rectangle((x1, y1, max(x1, x2 - 1), max(y1, y2 - 1)), outline="#ff2d95")
                # The number must not hide a small icon, so it is smaller and mostly above the box.
                is_small = min(x2 - x1, y2 - y1) < 70
                font, top = (small, max(0, y1 - 8)) if is_small else (big, y1)
                box = draw.textbbox((x1 + 2, top), str(e.number), font=font)
                draw.rectangle((x1, top, box[2] + 1, box[3] + 1), fill="#ff2d95")
                draw.text((x1 + 2, top), str(e.number), fill="white", font=font)
        out = io.BytesIO()
        picture.save(out, "JPEG", quality=80)
        return out.getvalue()


def _simple(text: str) -> str:
    return " ".join(text.casefold().split())


def _has_words(text: str, words: str) -> bool:
    return bool(words) and re.search(rf"(?<!\w){re.escape(words)}(?!\w)", text) is not None


def _same_picture(a: Image.Image, b: Image.Image) -> bool:
    """Strict: two letters for one icon do little harm, one letter for two icons does."""
    difference = ImageChops.difference(a, b).convert("L")
    return ImageStat.Stat(difference).mean[0] < 1.5 and difference.getextrema()[1] < 60
