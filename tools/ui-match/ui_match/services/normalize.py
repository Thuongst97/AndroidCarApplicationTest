"""Brings both sides to dp, with the origin at the top left of the compared area (plan 6.1)."""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image

SIDES = ("top", "bottom", "left", "right")
# How far (red, green and blue together) a pixel must be from the background to be seen.
SEEN = 40


class SizeMismatch(ValueError):
    """The two screens cannot be compared: the run reports ERROR, never PASS or FAIL."""


def px_to_dp(px: float, density_dpi: float) -> float:
    return px / (density_dpi / 160)


@dataclass(frozen=True)
class Insets:
    """dp that only one side shows (system bars). Positive: only the design has them, so they are cut
    from the design. Negative: only the capture has them."""
    top: float = 0
    bottom: float = 0
    left: float = 0
    right: float = 0

    @classmethod
    def of(cls, values: dict | None) -> "Insets":
        return cls(**{k: float((values or {}).get(k) or 0) for k in SIDES})

    def design_cut(self) -> dict:
        return {k: max(getattr(self, k), 0) for k in SIDES}

    def capture_cut(self) -> dict:
        return {k: max(-getattr(self, k), 0) for k in SIDES}


@dataclass
class Side:
    image: np.ndarray  # RGB, already cut
    width: float  # dp
    height: float
    elements: list[dict]
    _sizes: dict = field(default_factory=dict, repr=False)

    @property
    def scale(self) -> float:
        """Image pixels per dp."""
        return self.image.shape[1] / self.width

    def at(self, scale: float) -> np.ndarray:
        """The image with `scale` pixels per dp. Resized as a whole: cut first, each part would be rounded in its own way,
        and thin letters of a small image would look different."""
        size = max(1, round(self.width * scale)), max(1, round(self.image.shape[0] * scale / self.scale))
        if size == self.image.shape[1::-1]:
            return self.image
        if size not in self._sizes:
            self._sizes[size] = cv2.resize(self.image, size, interpolation=cv2.INTER_AREA)
        return self._sizes[size]


def load_rgb(path) -> np.ndarray:
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))


def insets_of(values: dict | None, spec: dict | None) -> Insets:
    """A component is shown alone: there are no system bars around it."""
    return Insets() if background_of(spec) else Insets.of(values)


def background_of(spec: dict | None) -> str | None:
    """Only the frame of a component has one."""
    return spec["frame"].get("background") if spec else None


def cut(image: np.ndarray, width: float, height: float, elements: list[dict], by: dict) -> Side:
    sx, sy = image.shape[1] / width, image.shape[0] / height
    h, w = image.shape[:2]
    area = image[round(by["top"] * sy): h - round(by["bottom"] * sy), round(by["left"] * sx): w - round(by["right"] * sx)]
    if not area.size:
        raise SizeMismatch("Phần bù lớn hơn cả màn hình. Sửa lại trong Cài đặt.")
    moved = [{**e, "bounds_dp": {**e["bounds_dp"], "x": e["bounds_dp"]["x"] - by["left"],
                                 "y": e["bounds_dp"]["y"] - by["top"]}} for e in elements]
    return Side(area, width - by["left"] - by["right"], height - by["top"] - by["bottom"], moved)


def frame_dp(spec: dict, density_dpi: float) -> tuple[float, float]:
    """`frame` is in the unit the designer drew in; `bounds_dp` is always dp."""
    frame = spec["frame"]
    if frame["unit"] == "px":
        return px_to_dp(frame["w"], density_dpi), px_to_dp(frame["h"], density_dpi)
    return frame["w"], frame["h"]


def prepare(design_image: np.ndarray, spec: dict | None, capture_image: np.ndarray, capture: dict,
            insets: Insets) -> tuple[Side, Side]:
    if background_of(spec) and capture.get("source") != "compose_test":
        raise SizeMismatch("Thành phần chỉ so được bằng kiểm thử Compose, vì ảnh chụp thiết bị là cả màn hình.")
    display = capture["display"]
    dpi = display["density_dpi"]
    cw, ch = px_to_dp(display["width_px"], dpi), px_to_dp(display["height_px"], dpi)
    device = cut(capture_image, cw, ch, capture["elements"], insets.capture_cut())
    out = insets.design_cut()
    if spec:
        dw, dh = frame_dp(spec, dpi)
    else:
        # An image has no unit: it must show the same area as the device, plus the declared insets.
        dw, dh = device.width + out["left"] + out["right"], device.height + out["top"] + out["bottom"]
        ratio_image, ratio_screen = design_image.shape[1] / design_image.shape[0], dw / dh
        if abs(ratio_image / ratio_screen - 1) > 0.01:
            raise SizeMismatch(
                f"Tỷ lệ khung hình khác nhau: Figma {design_image.shape[1]}×{design_image.shape[0]}, "
                f"thiết bị {display['width_px']}×{display['height_px']}. Xuất đúng khung của màn hình này, "
                "hoặc khai báo phần bù trong Cài đặt.")
    design = cut(design_image, dw, dh, spec["elements"] if spec else [], out)
    if abs(design.width - device.width) > 1 or abs(design.height - device.height) > 1:
        if not background_of(spec):  # the whole display: a test device can be set to the size of the design
            off = insets.capture_cut()
            w, h = design.width + off["left"] + off["right"], design.height + off["top"] + off["bottom"]
            raise SizeMismatch(
                f"Kích thước khác nhau: Figma {design.width:g}×{design.height:g} dp, thiết bị {device.width:g}×{device.height:g} dp "
                f"({display['width_px']}×{display['height_px']} px, density {dpi}). Nếu là máy thử, chạy: adb shell wm size {w:.0f}x{h:.0f}, "
                "rồi adb shell wm density 160. Nếu là màn hình thật, kiểm tra đơn vị của khung và phần bù trong Cài đặt.")
        raise SizeMismatch(
            f"Kích thước khác nhau: Figma {design.width:g}×{design.height:g} dp, thiết bị {device.width:g}×{device.height:g} dp. "
            "Kiểm tra đơn vị của khung và phần bù trong Cài đặt.")
    return design, device


def dominant_color(side: Side, bounds: dict) -> tuple[int, int, int] | None:
    """The background color of an element, or None when no color fills enough of it."""
    s = side.scale
    # Stay inside rounded corners and borders.
    mx, my = bounds["w"] * 0.15, bounds["h"] * 0.15
    x0, x1 = round((bounds["x"] + mx) * s), round((bounds["x"] + bounds["w"] - mx) * s)
    y0, y1 = round((bounds["y"] + my) * s), round((bounds["y"] + bounds["h"] - my) * s)
    area = side.image[max(y0, 0):max(y1, 0), max(x0, 0):max(x1, 0)].reshape(-1, 3)
    if len(area) < 4:
        return None
    keys = (area >> 2).astype(np.int32) @ np.array([1 << 12, 1 << 6, 1])
    values, counts = np.unique(keys, return_counts=True)
    if counts.max() < 0.4 * len(area):
        return None
    return tuple(int(v) for v in np.median(area[keys == values[counts.argmax()]], axis=0))


def seen_bounds(side: Side, element: dict) -> dict | None:
    """The bounds of what the image shows of an element, in dp: everything in its box that has another color than the
    background. None when the background is not one color, or nothing is on it."""
    s, box = side.scale, element["bounds_dp"]
    x0, y0, x1, y1 = (round(v * s) for v in (box["x"], box["y"], box["x"] + box["w"], box["y"] + box["h"]))
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, side.image.shape[1]), min(y1, side.image.shape[0])
    area = side.image[y0:y1, x0:x1].astype(np.int32)
    if not area.size:
        return None
    if element["text"]:
        behind = dominant_color(side, box)
    else:  # what is right around it, because the element itself may have a color
        top, left = max(y0 - 2, 0), max(x0 - 2, 0)
        around = side.image[top:y1 + 2, left:x1 + 2].reshape(-1, 3).astype(np.int32)
        ring = np.ones((min(y1 + 2, side.image.shape[0]) - top, min(x1 + 2, side.image.shape[1]) - left), bool)
        ring[y0 - top:y1 - top, x0 - left:x1 - left] = False
        colors = around[ring.ravel()]
        behind = np.median(colors, axis=0) if len(colors) else None
        if behind is not None and (np.abs(colors - behind).sum(1) > SEEN).mean() > 0.3:
            behind = None
    if behind is None:
        return None
    seen = np.abs(area - np.asarray(behind)).sum(2) > SEEN
    for other in side.elements:  # what lies over it is another element
        o = other["bounds_dp"]
        if other["id"] == element["id"] or o["x"] <= box["x"] + 1 and o["x"] + o["w"] >= box["x"] + box["w"] - 1 \
                and o["y"] <= box["y"] + 1 and o["y"] + o["h"] >= box["y"] + box["h"] - 1:
            continue
        seen[max(round((o["y"] - 1) * s) - y0, 0):max(round((o["y"] + o["h"] + 1) * s) - y0, 0),
             max(round((o["x"] - 1) * s) - x0, 0):max(round((o["x"] + o["w"] + 1) * s) - x0, 0)] = False
    rows, columns = np.flatnonzero(seen.sum(1) >= 2), np.flatnonzero(seen.any(0))
    if not len(rows) or not len(columns):
        return None
    return {k: round(float(v) / s, 1) for k, v in (("x", x0 + columns[0]), ("y", y0 + rows[0]),
                                                  ("w", columns[-1] - columns[0] + 1), ("h", rows[-1] - rows[0] + 1))}


def corner_radii(side: Side, bounds: dict) -> list[float | None]:
    """The radius of each corner in dp (top left, top right, bottom right, bottom left), measured in the image: by how
    many pixels of the corner have the color of what is outside. None where the edge is too faint to see, or the
    image has less than one pixel per dp."""
    k = side.scale
    pad = max(3, round(4 * k))
    x, y, w, h = (round(bounds[v] * k) for v in "xywh")
    if min(w, h) < 6 or k < 0.99:
        return [None] * 4
    found = []
    # Mirrored, so that every corner is a top left one.
    for flip_x, flip_y in ((False, False), (True, False), (True, True), (False, True)):
        image = side.image[::-1 if flip_y else 1, ::-1 if flip_x else 1].astype(np.int32)
        left = image.shape[1] - x - w if flip_x else x
        top = image.shape[0] - y - h if flip_y else y
        found.append(_corner(image, left, top, w, h, pad, k))
    return found


def _corner(image: np.ndarray, left: int, top: int, w: int, h: int, pad: int, scale: float) -> float | None:
    if left < pad or top < pad or left + w > image.shape[1] or top + h > image.shape[0]:
        return None
    outside = np.median(image[top - pad:top - 1, left - pad:left - 1].reshape(-1, 3), axis=0)

    def edge(line: np.ndarray) -> int | None:
        """Where the element starts on a line of colors from outside to inside."""
        away = np.abs(line - outside).sum(1)
        size = away[pad:2 * pad].max()
        if size < 12 or away[0] > size / 3:  # hardly another color, or something else is next to it
            return None
        first = int(np.argmax(away > size / 2))
        return first - pad

    dy = edge(image[top - pad:top + pad, left + w // 2])
    dx = edge(image[top + h // 2, left - pad:left + pad])
    if dx is None or dy is None:
        return None
    left, top, half = left + dx, top + dy, min(w, h) // 2
    corner = np.abs(image[top:top + half, left:left + half] - outside).sum(2)
    # The color right behind the edge is a border, when there is one.
    rim = min(np.abs(image[top:top + 2, left + w // 2 - dx] - outside).sum(1).max(), np.abs(image[top + h // 2 - dy, left:left + 2] - outside).sum(1).max())
    empty = corner < rim / 2
    # Only what is connected with the corner, row by row: a hole in the middle does not count.
    rows = [int(np.argmin(r)) if not r.all() else half for r in empty]
    cut = 0
    for n, length in enumerate(rows):
        if not length:
            break
        cut += min(length, rows[n - 1] if n else length)
    if cut >= 0.6 * half * half:
        return None  # not a corner at all
    return round(float(np.sqrt(cut / (1 - np.pi / 4))) / scale, 1)
