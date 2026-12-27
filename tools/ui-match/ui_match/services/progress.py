"""What a long request is doing right now, for the page that waits for it. Kept in memory only."""
from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

STEPS = ("read", "render", "download", "write")
KEY = re.compile(r"[\w\-]{8,64}")

_running: dict[str, dict] = {}
_current: ContextVar[dict | None] = ContextVar("progress", default=None)


@contextmanager
def track(key: str | None) -> Iterator[None]:
    """Threads that Starlette starts for this request report here, too: they get a copy of the context."""
    if not key or not KEY.fullmatch(key):
        yield
        return
    state = _running[key] = {}
    token = _current.set(state)
    try:
        yield
    finally:
        _current.reset(token)
        _running.pop(key, None)


def report(step: str, done: int = 0, total: int = 0, wait_s: int = 0) -> None:
    """Does nothing when nobody waits, for example in a terminal."""
    state = _current.get()
    if state is not None:
        state.update(step=step, done=done, total=total, wait_s=wait_s)


def waiting(seconds: int) -> None:
    state = _current.get()
    if state is not None:
        state["wait_s"] = seconds


def of(key: str) -> dict:
    return dict(_running.get(key, {}))
