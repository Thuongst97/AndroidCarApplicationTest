"""The devices that UI Match remembers, so that one that is off stays in the list and a removed one stays away."""
from __future__ import annotations

import json

from ..models import Setting
from ..store import Store
from .live import NETWORK

KEY = "devices"
SHOWN = ("model", "width_px", "height_px", "density_dpi", "width_dp", "height_dp", "build", "android")


def _read(store: Store) -> dict:
    with store.session() as s:
        row = s.get(Setting, KEY)
    return {"known": {}, "removed": [], **(json.loads(row.value) if row else {})}


def _write(store: Store, book: dict) -> None:
    with store.session() as s:
        s.merge(Setting(key=KEY, value=json.dumps(book, ensure_ascii=False)))
        s.commit()


def removed(store: Store) -> list[str]:
    return _read(store)["removed"]


def remember(store: Store, found: list[dict]) -> None:
    book = _read(store)
    now = {**book["known"], **{d["serial"]: {k: d.get(k) for k in SHOWN} for d in found if d["serial"] not in book["removed"]}}
    if now != book["known"]:
        _write(store, {**book, "known": now})


def remove(store: Store, serial: str) -> None:
    """adb finds a device on USB, and one that is paired over Wi-Fi, again by itself. So its name is kept as removed."""
    book = _read(store)
    _write(store, {**book, "removed": sorted({*book["removed"], serial})})


def restore(store: Store, serial: str) -> None:
    book = _read(store)
    if serial in book["removed"]:
        _write(store, {**book, "removed": [x for x in book["removed"] if x != serial]})


def link(serial: str) -> str:
    if serial.startswith("emulator-"):
        return "Emulator"
    return "Mạng" if NETWORK.fullmatch(serial) or "_adb" in serial else "USB"


def listed(store: Store, found: list[dict], starting: list[str], chosen: str | None) -> list[dict]:
    """Every device for the Device page: the connected ones first."""
    book = _read(store)
    known = {k: v for k, v in book["known"].items() if k not in book["removed"]}
    here = {d["serial"] for d in found} | set(starting)
    off = [x for x in dict.fromkeys([*([chosen] if chosen else []), *known]) if x not in here]
    return [{**d, "state": "on", "link": link(d["serial"])} for d in found] \
        + [{"model": x, **known.get(x, {}), "serial": x, "state": "booting", "link": link(x)} for x in starting] \
        + [{"model": x, **known.get(x, {}), "serial": x, "state": "off", "link": link(x)} for x in off]
