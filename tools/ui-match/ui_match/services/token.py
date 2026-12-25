"""The Figma token lives in the operating system's keyring. It is never written anywhere else."""
from __future__ import annotations

import os

import keyring
from keyring.errors import KeyringError

SERVICE, USER = "ui-match", "figma"
_memory: str | None = None  # when this PC has no keyring: until the program stops


def get() -> str | None:
    if os.environ.get("FIGMA_TOKEN"):  # a machine without a keyring
        return os.environ["FIGMA_TOKEN"]
    try:
        return keyring.get_password(SERVICE, USER) or _memory
    except KeyringError:
        return _memory


def save(token: str) -> bool:
    """False when it is only kept in memory."""
    global _memory
    try:
        keyring.set_password(SERVICE, USER, token)
        _memory = None
        return True
    except KeyringError:
        _memory = token
        return False


def where() -> str:
    if os.environ.get("FIGMA_TOKEN"):
        return "Đang dùng biến môi trường FIGMA_TOKEN."
    if _memory:
        return "Máy này không có kho mật khẩu, nên token chỉ được giữ đến khi tắt UI Match."
    return "Token được lưu trong kho mật khẩu của máy."
