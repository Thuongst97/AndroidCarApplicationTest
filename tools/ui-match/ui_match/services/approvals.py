"""Remembers which configuration a person confirmed, so that `verify` notices anything that changed
afterwards: thresholds, insets, masks, and the required / ignored / dynamic marks."""
from __future__ import annotations

import hashlib
import json

from ..models import Project, Screen, now


def digest(value) -> str:
    return "sha256:" + hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def settings_part(p: Project) -> dict:
    return {"thresholds": p.thresholds, "insets": p.insets, "frame_unit": p.frame_unit, "density_dpi": p.density_dpi}


def screen_part(screen: Screen) -> dict:
    return {"mapping": screen.mapping, "masks": screen.masks}


def _approve(p: Project, part: str, value, by: str) -> None:
    p.approved = {**p.approved, part: {"hash": digest(value), "by": by, "at": now().strftime("%Y-%m-%dT%H:%M:%SZ")}}


def approve_settings(p: Project, by: str) -> None:
    _approve(p, "settings", settings_part(p), by)


def approve_screen(p: Project, screen: Screen, by: str) -> None:
    _approve(p, f"screen:{screen.name}", screen_part(screen), by)


def unapproved(p: Project, screens: list[Screen]) -> list[str]:
    """What changed since a person confirmed it, in words."""
    found = []
    if p.approved.get("settings", {}).get("hash") != digest(settings_part(p)):
        found.append("Ngưỡng hoặc phần bù đã đổi mà chưa có người xác nhận.")
    for screen in screens:
        seen = p.approved.get(f"screen:{screen.name}")
        # Never confirmed and still empty: nothing was loosened.
        if seen is None and not screen.mapping and not screen.masks:
            continue
        if seen is None or seen["hash"] != digest(screen_part(screen)):
            found.append(f"Vùng che hoặc phần ghép của {screen.name} đã đổi mà chưa có người xác nhận.")
    return found


def export(p: Project, screens: list[Screen]) -> dict:
    """ui-match/approvals.json: the same information for review in Git and for other machines."""
    return {
        "schema_version": 1,
        "settings": settings_part(p),
        "screens": {x.name: screen_part(x) for x in screens if x.mapping or x.masks},
        "approved": p.approved,
        "verified": {x.name: x.verified for x in screens if x.verified},
    }


def load(p: Project, screens: list[Screen], data: dict) -> None:
    for key, value in data["settings"].items():
        if key in ("thresholds", "insets", "frame_unit", "density_dpi"):
            setattr(p, key, value)
    p.approved = data["approved"]
    for x in screens:
        part = data["screens"].get(x.name, {})
        x.mapping, x.masks = part.get("mapping", {}), part.get("masks", [])
        x.verified = data["verified"].get(x.name, {})
