"""The stop for a person: opens the page to review, and waits until the person looked at every screen.

It only reads what the person decided, except for `approve_by_agent`: a person switches that on for a chat."""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import time

import httpx

from ..models import Project
from ..store import Store, UserError, screens_of
from . import cases, evidence, pipeline, workflow

PORTS = 10  # how many are tried, starting with the wanted one
APPROVAL = ("review_cases",)
WAITS = ("review_cases", "confirm_mapping")  # next steps of a person before anything is built


# ---- The web app -----------------------------------------------------------------------------------------

def mark(store: Store) -> str:
    """Tells the servers of two data folders apart."""
    return hashlib.sha256(str(store.dir).encode()).hexdigest()[:16]


def ask(store: Store, port: int, project_id: int, waiting: bool = False) -> dict | None:
    """{watched}: whether a page of this project is open. None: nobody answers. {} : somebody else is on this port."""
    try:
        r = httpx.get(f"http://127.0.0.1:{port}/health", params={"project": project_id, "waiting": int(waiting)}, timeout=3, trust_env=False)
        data = r.json() if r.status_code == 200 else {}
    except httpx.ConnectError:
        return None
    except (httpx.HTTPError, ValueError):
        return {}
    return data if isinstance(data, dict) and data.get("app") == "ui-match" and data.get("data") == mark(store) else {}


def start_server(store: Store, port: int) -> None:
    """Keeps running when this command ends."""
    apart = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {"start_new_session": True}
    with open(store.dir / "serve.log", "ab") as log:
        subprocess.Popen([sys.executable, "-m", "ui_match", "serve", "--port", str(port), "--data", str(store.dir)], stdin=subprocess.DEVNULL, stdout=log, stderr=log, **apart)


def server(store: Store, project_id: int, port: int, launch=start_server) -> tuple[int, bool]:
    """The port of the web app, which is started when it does not run yet, and whether it was started now."""
    free = None
    for p in range(port, port + PORTS):
        found = ask(store, p, project_id)
        if found:
            return p, False
        if found is None and free is None:
            free = p
    if free is None:
        raise UserError("Không còn port trống để mở ứng dụng web. Chọn port khác bằng --port.")
    launch(store, free)
    for _ in range(100):
        if ask(store, free, project_id):
            return free, True
        time.sleep(0.2)
    raise UserError(f"Ứng dụng web không khởi động được. Xem {store.dir / 'serve.log'}.")


def can_open_browser() -> bool:
    """A container has none, and a browser in the terminal would block."""
    return sys.platform in ("win32", "darwin") or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


# ---- What the person decided -----------------------------------------------------------------------------

def _decisions(store: Store, project_id: int) -> str:
    """Changes when a person did something. Cheaper than the status, which reads the source code."""
    with store.session() as s:
        project = s.get(Project, project_id)
        if not project:
            raise UserError("Dự án này đã bị xóa.")
        return repr((project.approved, project.lock_hash, [(x.name, x.mapping) for x in screens_of(s, project_id)]))


def _steps(store: Store, s, project: Project) -> dict[str, dict]:
    """A screen that the app already has needs no approval to go on, but whoever opens the review wants an answer for it."""
    rows = {r["screen_id"]: r for r in pipeline.status(store, s, project, workflow.config_of(project))}
    for name, r in rows.items():
        if f"cases:{name}" not in project.approved and r["next_step"] not in WAITS and not r.get("problem"):
            r["next_step"] = "review_cases"
    return rows


def approve_by_agent(store: Store, project_id: int, names: list[str], unseen: bool) -> list[str]:
    """Only for a chat in which a person allowed it. What looks wrong is approved too, but the report says so.
    `unseen`: the model cannot see pictures."""
    with store.session() as s:
        project = s.get(Project, project_id)
        config = workflow.config_of(project)
        rows = _steps(store, s, project)
        waits = [x for x in screens_of(s, project_id) if x.name in names and rows.get(x.name, {}).get("next_step") == "review_cases"]
        found = evidence.suspicious(store, s, screens_of(s, project_id), config, [x.name for x in waits])
        for x in waits:
            notes = found.get(x.name, []) + (["Trợ lý không xem được ảnh, chỉ chọn theo tên và chữ trong bản thiết kế."] if unseen else [])
            workflow.review_cases(store, s, project, x, evidence.AGENT, {}, cases.content_hash(cases.behaviour(config, x.name)), notes)
        s.commit()
        return [x.name for x in waits]


def look(store: Store, project_id: int, names: list[str], waits: tuple[str, ...] = WAITS) -> dict:
    """The chat waits only for test cases: the pairs of a screen that the app has can be confirmed any time."""
    with store.session() as s:
        project = s.get(Project, project_id)
        rows = _steps(store, s, project)
    steps = {n: rows[n]["next_step"] for n in names if n in rows}
    return {"done": not any(x in waits for x in steps.values()),
            "waiting": [n for n, x in steps.items() if x in waits],
            "edit": [{"screen_id": n, "notes": rows[n]["cases"]["notes"]} for n, x in steps.items() if x == "edit_cases"],
            "ready": [{"screen_id": n, "next_step": x} for n, x in steps.items() if x not in (*waits, "edit_cases")],
            "removed": [n for n in names if n not in rows]}


def path_for(store: Store, project_id: int, names: list[str]) -> str:
    """The page of the first screen that waits."""
    with store.session() as s:
        project = s.get(Project, project_id)
        steps = {n: r["next_step"] for n, r in _steps(store, s, project).items() if n in names}
    name = next((n for n in names if steps.get(n) in WAITS), None)
    kind = "mapping" if steps.get(name) == "confirm_mapping" else "cases"
    return f"/projects/{project_id}/{kind}" + (f"?screen={name}" if name else "")


def wait(store: Store, project_id: int, names: list[str], port: int, seconds: float, every: float = 2) -> dict:
    end, before, found = time.monotonic() + seconds, None, look(store, project_id, names)
    while not found["done"] and time.monotonic() < end:
        ask(store, port, project_id, waiting=True)  # the page then says that the agent goes on by itself
        time.sleep(min(every, max(0.0, end - time.monotonic())))
        now = _decisions(store, project_id)
        if now != before:
            before, found = now, look(store, project_id, names)
    return found
