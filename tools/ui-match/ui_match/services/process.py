"""Runs external programs: always an argument list, never a shell."""
from __future__ import annotations

import os
import signal
import subprocess
import tempfile
import threading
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
        merge_errors: bool = True, on_line: Callable[[str], None] | None = None) -> Done:
    """`tick` is called while the program runs. It may raise Cancelled, which stops the program.
    `on_line` gets each line as soon as the program writes it, in another thread."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        group = {} if os.name == "nt" else {"start_new_session": True}
        written = subprocess.PIPE if on_line else out
        p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=written, stderr=(subprocess.STDOUT if on_line else out) if merge_errors else err, cwd=cwd, **group)
        lines: list[bytes] = []

        def follow() -> None:
            for line in p.stdout:
                lines.append(line)
                on_line(line.decode("utf-8", "replace").rstrip("\r\n"))

        reader = threading.Thread(target=follow, daemon=True) if on_line else None
        if reader:
            reader.start()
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
        if reader:
            reader.join(5)
        out.seek(0)
        data = b"".join(lines) if reader else out.read()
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
