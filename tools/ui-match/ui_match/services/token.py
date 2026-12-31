"""The Figma token lives in UI Match's database, so that everyone who uses the same server or data folder has it.
It is never shown again, and never written to a log, a report, a URL or the app's repository."""
from __future__ import annotations

import os

import keyring
from keyring.errors import KeyringError

from ..models import Setting
from ..store import Store

KEY = "figma_token"


def get(store: Store | None) -> str | None:
    """`store`: None when this machine has no database yet."""
    if os.environ.get("FIGMA_TOKEN"):
        return os.environ["FIGMA_TOKEN"]
    if store:
        with store.session() as s:
            if row := s.get(Setting, KEY):
                return row.value
    # Older versions kept it in the keyring of the machine: move it over once.
    try:
        old = keyring.get_password("ui-match", "figma")
    except KeyringError:
        old = None
    if old and store:
        save(store, old)
    return old


def save(store: Store, value: str) -> None:
    with store.session() as s:
        s.merge(Setting(key=KEY, value=value))
        s.commit()


def where() -> str:
    if os.environ.get("FIGMA_TOKEN"):
        return "Đang dùng biến môi trường FIGMA_TOKEN."
    return "Token được lưu trong cơ sở dữ liệu của UI Match, dùng chung cho mọi người mở ứng dụng web này."
