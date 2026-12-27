"""Runs started from the web app: one worker per device, so devices work in parallel."""
from __future__ import annotations

import threading
from queue import Queue

from .services.runner import Execution


class Jobs:
    def __init__(self, store, **execution_options):
        self._store, self._options = store, execution_options
        self.ids: set[int] = set()  # every other run comes from the CLI, so from an agent or a terminal
        self._queues: dict[str | None, Queue] = {}
        self._lock = threading.Lock()

    def start(self, run_id: int, serial: str | None) -> None:
        self.ids.add(run_id)
        with self._lock:
            if serial not in self._queues:
                self._queues[serial] = Queue()
                threading.Thread(target=self._work, args=(self._queues[serial],), daemon=True).start()
            self._queues[serial].put(run_id)

    def _work(self, queue: Queue) -> None:
        while True:
            Execution(self._store, queue.get(), **self._options).execute()
            queue.task_done()

    def wait(self) -> None:
        for queue in list(self._queues.values()):
            queue.join()
