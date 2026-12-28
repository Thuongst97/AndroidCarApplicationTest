from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlmodel import Session, select

from ..i18n import environment, language, t
from ..models import Project
from ..services import devices as book
from ..services import pipeline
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


def page(request: Request, name: str, **context):
    """Renders a template. With `project`, also fills the menu and its counter."""
    project = context.get("project")
    if isinstance(project, Project):
        store = request.app.state.store
        with store.session() as s:
            try:
                rows = statuses(store, s, project)
                context.setdefault("waiting", sum(r["next_step"] in pipeline.FOR_A_PERSON for r in rows))
            except (UserError, OSError, ValueError) as e:
                context.setdefault("flash", {"kind": "bad", "text": f"Không đọc được repo của project: {e}"})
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
            raise UserError(f"Hai frame cùng dùng tên screen “{name}”.")
        found[name] = {"node_id": node, "screen_id": name, "name": str(form.get(f"name_{node}") or name), "component": f"part_{node}" in form}
    return list(found.values())


def go(url: str) -> RedirectResponse:
    return RedirectResponse(url, 303)


def wants_json(request: Request) -> bool:
    return "application/json" in request.headers.get("accept", "")


def devices(request: Request) -> tuple[list[dict], str | None]:
    store = request.app.state.store
    try:
        away = book.removed(store)
        found = [d.as_dict() for d in request.app.state.list_devices() if d.serial not in away]
        book.remember(store, found)
        return found, None
    except Exception as e:  # a missing adb must not break the page
        return [], str(e)
