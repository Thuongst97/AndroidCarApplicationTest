"""Brings both sides to dp, with the origin at the top left of the compared area (plan 6.1)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image

SIDES = ("top", "bottom", "left", "right")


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

    @property
    def scale(self) -> float:
        """Image pixels per dp."""
        return self.image.shape[1] / self.width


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
        raise SizeMismatch("Component chỉ so được bằng Compose test, vì ảnh chụp device là cả màn hình.")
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
                f"device {display['width_px']}×{display['height_px']}. Export đúng frame của màn hình này, "
                "hoặc khai báo phần bù trong Cài đặt.")
    design = cut(design_image, dw, dh, spec["elements"] if spec else [], out)
    if abs(design.width - device.width) > 1 or abs(design.height - device.height) > 1:
        raise SizeMismatch(
            f"Kích thước khác nhau: Figma {design.width:g}×{design.height:g} dp, device {device.width:g}×{device.height:g} dp. "
            "Kiểm tra đơn vị của frame và phần bù trong Cài đặt.")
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
