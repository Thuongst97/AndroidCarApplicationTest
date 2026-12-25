"""Runs external programs: always an argument list, never a shell."""
from __future__ import annotations

import os
import signal
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass


class Cancelled(Exception):
    pass


@dataclass
class Done:
    code: int
    out: bytes = b""
    timed_out: bool = False

    @property
    def text(self) -> str:
        return self.out.decode("utf-8", "replace")


def run(argv: list[str], timeout: float = 60, cwd=None, tick: Callable[[], None] | None = None,
        merge_errors: bool = True) -> Done:
    """`tick` is called while the program runs. It may raise Cancelled, which stops the program."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        group = {} if os.name == "nt" else {"start_new_session": True}
        p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=out if merge_errors else err, cwd=cwd, **group)
        deadline = time.monotonic() + timeout
        timed_out = False
        try:
            while True:
                try:
                    p.wait(0.2)
                    break
                except subprocess.TimeoutExpired:
                    if tick:
                        tick()
                    if time.monotonic() > deadline:
                        timed_out = True
                        _kill(p)
                        break
        except BaseException:
            _kill(p)
            raise
        out.seek(0)
        data = out.read()
        if not merge_errors and p.returncode:
            err.seek(0)
            data += err.read()
        return Done(p.returncode, data, timed_out)


def _kill(p: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    else:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    p.wait()
