from __future__ import annotations

import math
import threading
import time
from pathlib import Path
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from sqlmodel import Session, select
from starlette.datastructures import FormData

from ..i18n import environment, language, t
from ..models import Project
from ..services import devices as book
from ..services import pipeline
from ..services.device import DeviceError
from ..services.workflow import config_of
from ..store import Store, UserError


def get_session(request: Request):
    with request.app.state.store.session() as s:
        yield s


def get_store(request: Request) -> Store:
    return request.app.state.store


S = Annotated[Session, Depends(get_session)]
St = Annotated[Store, Depends(get_store)]


def find(s: Session, table, row_id: int):
    row = s.get(table, row_id)
    if row is None:
        raise HTTPException(404, t("Không tìm thấy."))
    return row


def statuses(store: Store, s: Session, project: Project) -> list[dict]:
    config = config_of(project)
    return pipeline.status(store, s, project, config) if config else []


def project_info(project: Project) -> dict:
    return {"id": project.id, "name": project.name, "title": project.title, "compose": bool(project.repo_dir)}


def page(request: Request, name: str, steps: list[dict] | None = None, **context):
    """Renders a template. With `project`, also fills the menu and its counter. `steps`: the statuses, when they are known already."""
    project = context.get("project")
    if isinstance(project, Project):
        store = request.app.state.store
        with store.session() as s:
            try:
                rows = steps if steps is not None else statuses(store, s, project)
                context.setdefault("waiting", sum(r["next_step"] in pipeline.FOR_A_PERSON for r in rows))
            except (UserError, OSError, ValueError) as e:
                context.setdefault("flash", {"kind": "bad", "text": f"Không đọc được kho mã của dự án: {e}"})
            context["other_projects"] = [project_info(p) for p in s.exec(select(Project).where(Project.id != project.id).order_by(Project.title))]
        context["project"] = project_info(project)
    return render(request, name, context)


def render(request: Request, name: str, context: dict, status_code: int = 200) -> HTMLResponse:
    return HTMLResponse(environment(language()).get_template(name).render(request=request, **context), status_code)


def chosen_frames(form) -> list[dict]:
    """What a person ticked in _figma.html."""
    found = {}
    for node in map(str, form.getlist("node")):
        name = str(form.get(f"screen_{node}", "")).strip()
        if name in found:
            raise UserError(f"Hai khung cùng dùng tên màn hình “{name}”.")
        found[name] = {"node_id": node, "screen_id": name, "name": str(form.get(f"name_{node}") or name), "component": f"part_{node}" in form}
    return list(found.values())


def go(url: str) -> RedirectResponse:
    return RedirectResponse(url, 303)


def wants_json(request: Request) -> bool:
    return "application/json" in request.headers.get("accept", "")


async def read_form(request: Request) -> FormData:
    """So that the endpoint itself needs no `await` and runs in a thread: its work must not stop the pages of the others."""
    return await request.form()


Sent = Annotated[FormData, Depends(read_form)]


def picture(request: Request, path: Path) -> Response:
    """The browser asks again each time, and gets the image only when it has another one."""
    at = path.stat()
    tag = f'"{at.st_mtime_ns:x}-{at.st_size:x}"'
    headers = {"Cache-Control": "no-cache", "ETag": tag}
    if tag in request.headers.get("if-none-match", ""):
        return Response(status_code=304, headers=headers)
    return FileResponse(path, headers=headers)


class Shared:
    """An answer of adb for everyone who asks within a few seconds. Clients would start one adb each otherwise."""

    def __init__(self, ask, seconds: float):
        self._ask, self._seconds, self._lock = ask, seconds, threading.Lock()
        self._at, self._key, self._answer = -math.inf, None, None

    def __call__(self, key=None):
        with self._lock:
            if key != self._key or time.monotonic() - self._at > self._seconds:
                self._answer = self._ask()
                self._at, self._key = time.monotonic(), key
            return self._answer

    def forget(self) -> None:
        self._at = -math.inf


def forget_devices(request: Request) -> None:
    """After connecting or removing one, so that the page shows it at once."""
    request.app.state.serials.forget()
    request.app.state.devices.forget()


def devices(request: Request) -> tuple[list[dict], str | None]:
    store, state = request.app.state.store, request.app.state
    try:
        away = book.removed(store)
        try:
            key = tuple(state.serials())
        except DeviceError:
            key = None  # said by the next line
        found = [d.as_dict() for d in state.devices(key) if d.serial not in away]
        book.remember(store, found)
        return found, None
    except Exception as e:  # a missing adb must not break the page
        return [], str(e)
