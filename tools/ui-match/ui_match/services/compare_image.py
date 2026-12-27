"""Compares two images cell by cell (plan 6.4). Used for the score only when there is no spec."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from skimage.color import deltaE_ciede2000, rgb2lab
from skimage.metrics import structural_similarity

from .compare_spec import Finding, Result
from .normalize import Side

CELL = 16
# For the red boxes in the report, not for the score: a difference that is easy to see, and how far one box reaches.
SEEN_DELTA_E, JOIN_DP = 8, 12
# Suggested severity of a differing region, by its size in dp²: a 48dp touch target or larger is high.
HIGH_DP2, MEDIUM_DP2 = 48 * 48, 24 * 24


@dataclass
class ImageDiff:
    result: Result
    picture: np.ndarray  # RGB: the device image with the differing cells marked


def _cells(values: np.ndarray, reduce) -> np.ndarray:
    rows, cols = -(-values.shape[0] // CELL), -(-values.shape[1] // CELL)
    return np.array([[reduce(values[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL]) for c in range(cols)]
                     for r in range(rows)])


def _same_size(a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Scales the larger image down, so that no detail is invented."""
    w, h = min(a.shape[1], b.shape[1]), min(a.shape[0], b.shape[0])
    a, b = (i if i.shape[:2] == (h, w) else cv2.resize(i, (w, h), interpolation=cv2.INTER_AREA) for i in (a, b))
    return a, b


def compare(design: Side, device: Side, thresholds: dict, masks: list[dict] = ()) -> ImageDiff:
    a, b = _same_size(design.image, device.image)
    h, w = b.shape[:2]
    scale = w / device.width

    gray_a, gray_b = (cv2.cvtColor(i, cv2.COLOR_RGB2GRAY) for i in (a, b))
    _, ssim_map = structural_similarity(gray_a, gray_b, full=True, data_range=255)
    ssim = _cells(ssim_map, np.mean)
    # A light blur hides differences in anti-aliasing, which are not differences in color.
    lab_a, lab_b = (rgb2lab(cv2.GaussianBlur(i, (5, 5), 0)) for i in (a, b))
    color = _cells(deltaE_ciede2000(lab_a, lab_b).astype(np.float32), np.mean)
    flat = (_cells(gray_a, np.std) < 2) & (_cells(gray_b, np.std) < 2)

    masked = np.zeros(ssim.shape, bool)
    for m in masks:
        r0, r1 = int(m["y"] * scale // CELL), int(np.ceil((m["y"] + m["h"]) * scale / CELL))
        c0, c1 = int(m["x"] * scale // CELL), int(np.ceil((m["x"] + m["w"]) * scale / CELL))
        masked[max(r0, 0):max(r1, 0), max(c0, 0):max(c1, 0)] = True

    same_color = color <= thresholds["cell_delta_e"]
    # Empty on both sides says nothing. Counting it would hide a missing button behind the background.
    empty = flat & same_color
    counted = ~masked & ~empty
    bad = counted & ~((ssim >= thresholds["cell_ssim"]) & same_color)

    result = Result("image", passed=int((counted & ~bad).sum()), total=int(counted.sum()))
    if masked.any():
        result.not_checked.append({"element_id": "vùng che", "check": "region", "reason": "Nằm trong vùng che", "cells": int(masked.sum())})

    n, labels, stats, _ = cv2.connectedComponentsWithStats(bad.astype(np.uint8), connectivity=8)
    for i in range(1, n):
        c, r, cw, rh, cells = (int(v) for v in stats[i])
        bounds = {"x": round(c * CELL / scale, 1), "y": round(r * CELL / scale, 1),
                  "w": round(min(cw * CELL, w - c * CELL) / scale, 1), "h": round(min(rh * CELL, h - r * CELL) / scale, 1)}
        area = cells * (CELL / scale) ** 2
        severity = "high" if area >= HIGH_DP2 else "medium" if area >= MEDIUM_DP2 else "low"
        inside = labels == i
        result.findings.append(Finding(
            f"region_{bounds['x']:g}_{bounds['y']:g}", "region", severity, 100.0,
            round(float(np.clip(ssim[inside].mean(), 0, 1)) * 100, 1), "% giống", bounds, bounds, weight=cells))
    result.findings.sort(key=lambda f: -f.weight)

    picture = b.copy()
    tint = cv2.resize(bad.astype(np.uint8), None, fx=CELL, fy=CELL, interpolation=cv2.INTER_NEAREST)[:h, :w].astype(bool)
    dim = (picture * 0.45).astype(np.uint8)
    picture[~tint] = dim[~tint]
    picture[tint] = (picture[tint] * 0.55 + np.array([255, 70, 60]) * 0.45).astype(np.uint8)
    edges = cv2.findContours(tint.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    cv2.drawContours(picture, edges, -1, (255, 180, 171), max(1, round(w / 800)))
    for m in masks:
        x0, y0, x1, y1 = (round(v * scale) for v in (m["x"], m["y"], m["x"] + m["w"], m["y"] + m["h"]))
        picture[max(y0, 0):max(y1, 0), max(x0, 0):max(x1, 0)] = (120, 130, 136)
    return ImageDiff(result, picture)


# ---- For looking at the two images in the report --------------------------------------------------------

def likeness(design: np.ndarray, device: np.ndarray, width: float, thresholds: dict, masks: list[dict] = ()) -> dict:
    """Boxes around the places where a person sees a difference. The score is stricter: it also counts what is hardly seen."""
    a, b = _same_size(design, device)
    h, w = b.shape[:2]
    scale = w / width
    lab_a, lab_b = (rgb2lab(cv2.GaussianBlur(i, (3, 3), 0)) for i in (a, b))
    differs = (deltaE_ciede2000(lab_a, lab_b) > max(SEEN_DELTA_E, thresholds["cell_delta_e"])).astype(np.uint8)
    for m in masks:
        x0, y0, x1, y1 = (max(round(v * scale), 0) for v in (m["x"], m["y"], m["x"] + m["w"], m["y"] + m["h"]))
        differs[y0:y1, x0:x1] = 0
    same = int(1000 * (1 - differs.mean())) / 10
    # Letters of a line belong together, the lines of a list do not.
    reach = [max(3, round(v * scale)) for v in (JOIN_DP, JOIN_DP / 3)]
    joined = cv2.dilate(differs, np.ones((reach[1], reach[0]), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(joined, connectivity=8)
    marks = []
    for i in range(1, n):
        left, top, wide, tall = (int(v) for v in stats[i][:4])
        rows, cols = slice(top, top + tall), slice(left, left + wide)
        inside = np.argwhere((labels[rows, cols] == i) & (differs[rows, cols] > 0))
        if len(inside) < 6 * scale * scale:
            continue  # a few pixels, such as the edge of a rounded corner
        (y0, x0), (y1, x1) = inside.min(0), inside.max(0) + 1
        gap = round(3 * scale)
        x0, y0 = max(int(left + x0) - gap, 0), max(int(top + y0) - gap, 0)
        x1, y1 = min(int(left + x1) + gap, w), min(int(top + y1) + gap, h)
        marks.append([x0, y0, x1 - x0, y1 - y0])

    def within(m: list[int], o: list[int]) -> bool:
        return m != o and o[0] <= m[0] and o[1] <= m[1] and m[0] + m[2] <= o[0] + o[2] and m[1] + m[3] <= o[1] + o[3]

    return {"width": w, "height": h, "same": same, "marks": [m for m in marks if not any(within(m, o) for o in marks)]}


def alike(design: Side, device: Side, a: dict, b: dict, skip: list[tuple[dict, dict | None]] = (), slack_dp: float = 4) -> float | None:
    """Percent of the pixels of one element that look the same, wherever it is on each side: its place and size are
    checks of their own. `skip`: areas inside it on both sides. None when they leave too little to say anything."""
    # The part that both images show.
    left, top = max(0, -a["x"], -b["x"]), max(0, -a["y"], -b["y"])
    sizes = [(min(o["w"], side.width - o["x"]) - left, min(o["h"], side.height - o["y"]) - top) for side, o in ((design, a), (device, b))]
    if min(v for size in sizes for v in size) <= 0:
        return None
    scale = min(design.scale, device.scale)
    images, free = [], []
    for side, o, areas, (w, h) in ((design, a, [d for d, _ in skip], sizes[0]), (device, b, [c for _, c in skip if c], sizes[1])):
        k = side.scale
        x, y = o["x"] + left, o["y"] + top
        part = side.image[round(y * k):round((y + h) * k), round(x * k):round((x + w) * k)]
        size = max(1, round(w * scale)), max(1, round(h * scale))
        if not part.size:
            return None
        if part.shape[1::-1] != size:
            part = cv2.resize(part, size, interpolation=cv2.INTER_AREA)
        keep = np.ones(part.shape[:2], bool)
        for s in areas:  # 1 dp more, because letters reach over their box
            x0, y0, x1, y1 = (max(0, round(v * scale)) for v in (s["x"] - x - 1, s["y"] - y - 1, s["x"] + s["w"] - x + 1, s["y"] + s["h"] - y + 1))
            keep[y0:y1, x0:x1] = False
        images.append(rgb2lab(cv2.GaussianBlur(part, (3, 3), 0)).astype(np.float32))
        free.append(keep)
    h, w = min(i.shape[0] for i in images), min(i.shape[1] for i in images)

    def shifted(dx: int, dy: int) -> tuple[np.ndarray, ...]:
        rows, cols = h - abs(dy), w - abs(dx)
        one = slice(max(dy, 0), max(dy, 0) + rows), slice(max(dx, 0), max(dx, 0) + cols)
        two = slice(max(-dy, 0), max(-dy, 0) + rows), slice(max(-dx, 0), max(-dx, 0) + cols)
        both = free[0][one] & free[1][two]
        return images[0][one][both], images[1][two][both]

    # Bounds are rounded: half a pixel must not make a line of text look different.
    reach = max(1, round(scale))
    moves = [(dx, dy) for dx in range(-reach, reach + 1) for dy in range(-reach, reach + 1) if abs(dx) < w / 4 and abs(dy) < h / 4] or [(0, 0)]
    if (free[0][:h, :w] & free[1][:h, :w]).sum() < max(16, 0.02 * h * w):
        return None

    def off(move: tuple[int, int]) -> float:
        one, two = shifted(*move)
        return float((np.abs(one - two).sum(1) > SEEN_DELTA_E).mean()) if len(one) else 1.0

    one, two = shifted(*min(moves, key=lambda m: (off(m), abs(m[0]) + abs(m[1]))))
    if not len(one):
        return None
    same = float((deltaE_ciede2000(one, two) <= SEEN_DELTA_E).mean())
    # What only one side has, when it is much larger than the other.
    (w0, h0), (w1, h1) = sizes
    if abs(w0 - w1) > slack_dp or abs(h0 - h1) > slack_dp:
        same *= min(w0, w1) * min(h0, h1) / (max(w0, w1) * max(h0, h1))
    return int(1000 * same) / 10  # rounded down, so 100% means no difference
