"""The chat: the first page. It does the same as the other pages, which stay for whoever wants to do a step by hand."""
from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import PlainTextResponse
from sqlmodel import select

from ..chat import flow as flowing, text as writing
from ..chat.tools import app_folder
from ..i18n import environment, language, t
from ..llm import settings as llm_settings
from ..models import Chat, ChatItem, Project, Setting
from ..services import cases, handoff, token, workflow
from ..store import Store, UserError, latest_design, screens_of
from .. import views
from .common import S, St, find, go, page, wants_json

router = APIRouter()

LIGHT = {"text", "count", "design", "plan"}  # shown as one line; everything else is a card


def apps(s) -> list[dict]:
    """The folders that the chat can work in without asking."""
    rows = s.exec(select(Project).where(Project.repo_dir.is_not(None)).order_by(Project.id.desc()))
    return [{"title": p.title, "folder": p.repo_dir} for p in rows if Path(p.repo_dir).is_dir()]


def shown(request: Request, s, chat: Chat | None, **more):
    store = request.app.state.store
    chats = s.exec(select(Chat).order_by(Chat.updated.desc()).limit(60)).all()
    known = apps(s)
    last = s.get(Setting, "chat_auto")  # the last choice holds for the next chat
    return page(request, "chat.html", page="chat", auto=chat.auto if chat else bool(last and last.value), chat=chat, chats=chats, apps=known, llm=llm_settings.shown(store),
                folder=(chat.repo_dir if chat else more.pop("folder", "") or last_folder(s, known)) or "", has_projects=bool(s.exec(select(Project)).first()), **more)


def last_folder(s, known: list[dict]) -> str:
    last = s.exec(select(Chat.repo_dir).where(Chat.repo_dir.is_not(None)).order_by(Chat.updated.desc())).first()
    folders = [x["folder"] for x in known]
    return last if last and Path(last).is_dir() else folders[0] if len(folders) == 1 else ""


@router.get("/")
def home(request: Request, s: S, repo: str = ""):
    return shown(request, s, None, folder=repo)


@router.get("/chats/{chat_id}")
def open_chat(request: Request, chat_id: int, s: S):
    return shown(request, s, find(s, Chat, chat_id))


@router.post("/chats")
def new_chat(request: Request, s: S, text: Annotated[str, Form()], repo_dir: Annotated[str, Form()] = "", auto: Annotated[bool, Form()] = False):
    if not text.strip():
        raise UserError("Tin nhắn đang trống.")
    chat = Chat(repo_dir=folder_of(repo_dir) if repo_dir.strip() else None, auto=auto)
    s.merge(Setting(key="chat_auto", value="1" if auto else ""))
    s.add(chat)
    s.commit()
    request.app.state.chats.send(chat.id, text)
    url = f"/chats/{chat.id}"
    return {"id": chat.id, "url": url} if wants_json(request) else go(url)


def folder_of(text: str) -> str:
    if not (found := app_folder(text)):
        raise UserError(f"Không thấy ứng dụng Android (settings.gradle) trong “{text.strip()}”.")
    return str(found)


@router.post("/chats/{chat_id}/messages")
def send(request: Request, chat_id: int, s: S, text: Annotated[str, Form()]):
    find(s, Chat, chat_id)
    request.app.state.chats.send(chat_id, text)
    return {"ok": True}


@router.post("/chats/{chat_id}/stop")
def stop(request: Request, chat_id: int, s: S):
    find(s, Chat, chat_id)
    request.app.state.chats.stop(chat_id)
    return {"ok": True}


@router.post("/chats/{chat_id}/auto")
def set_auto(request: Request, chat_id: int, s: S, on: Annotated[bool, Form()] = False):
    find(s, Chat, chat_id)
    s.merge(Setting(key="chat_auto", value="1" if on else ""))
    s.commit()
    request.app.state.chats.set_auto(chat_id, on)
    return {"auto": on}


@router.post("/chats/{chat_id}/undo")
def undo(request: Request, chat_id: int, s: S):
    find(s, Chat, chat_id)
    request.app.state.chats.undo(chat_id)
    return {"ok": True}


@router.get("/chats/{chat_id}/log")
def log(request: Request, chat_id: int, s: S):
    find(s, Chat, chat_id)
    return PlainTextResponse(request.app.state.chats.log(chat_id), headers={"content-disposition": f'attachment; filename="chat-{chat_id}.jsonl"'})


@router.post("/chats/{chat_id}/delete")
def delete(request: Request, chat_id: int, s: S):
    find(s, Chat, chat_id)
    request.app.state.chats.delete(chat_id)
    return {"url": "/"} if wants_json(request) else go("/")


@router.post("/chats/{chat_id}/app")
def choose_app(request: Request, chat_id: int, s: S, repo_dir: Annotated[str, Form()]):
    chat = find(s, Chat, chat_id)
    if chat.state == "working":
        raise UserError("Trợ lý đang làm. Bấm Dừng trước, rồi đổi ứng dụng.")
    chats, folder = request.app.state.chats, folder_of(repo_dir)
    chats._set(chat_id, repo_dir=folder)
    if (item := chats.pending(chat_id)) and item.view.get("need") == "app":
        chats.go_on(chat_id)
    return {"folder": folder}


@router.post("/chats/{chat_id}/token")
def save_token(request: Request, chat_id: int, s: S, store: St, value: Annotated[str, Form(alias="token")]):
    find(s, Chat, chat_id)
    if not value.strip():
        raise UserError("Chưa có token.")
    token.save(store, value.strip())
    request.app.state.chats.go_on(chat_id)
    return {"ok": True}


@router.post("/llm")
def connect_llm(store: St, base_url: Annotated[str, Form()] = "", model: Annotated[str, Form()] = "", api_key: Annotated[str, Form()] = "",
                provider: Annotated[str, Form()] = "", copilot_model: Annotated[str, Form()] = "", token: Annotated[str, Form()] = ""):
    if provider == "copilot":
        llm_settings.connect_copilot(store, copilot_model, token)
    else:
        llm_settings.connect(store, base_url, model, api_key)
    return llm_settings.shown(store)


@router.post("/llm/delete")
def forget_llm(store: St):
    llm_settings.forget(store)
    return llm_settings.shown(store)


def said(x: ChatItem) -> str:
    """Sentences of UI Match itself follow the language of the page, also in an old chat. What a model wrote stays."""
    return "\n\n".join(t(p) for p in x.text.split("\n\n")) if x.view.get("kind") else x.text


# ---- What an open page asks for -------------------------------------------------------------------------------

@router.get("/chats/{chat_id}/updates")
def updates(request: Request, chat_id: int, s: S, store: St, rev: int = -1):
    """Everything that changed after `rev`, as HTML."""
    chat = find(s, Chat, chat_id)
    rows = s.exec(select(ChatItem).where(ChatItem.chat_id == chat_id, ChatItem.rev > rev).order_by(ChatItem.id)).all()
    env = environment(language())
    template = env.get_template("_chat_item.html")
    items, ready = [], llm_settings.shown(store)["ready"]
    for x in rows:
        if x.role == "assistant" and not x.text or x.name == "plan" and x.status != "failed":
            continue
        view = {**x.view, **live(s, store, x)}
        light = x.role == "tool" and x.status != "waiting" and view.get("kind", "text") in LIGHT
        if x.view.get("kind") == "hidden":  # between UI Match and the model
            items.append({"id": x.id, "gone": True})
            continue
        items.append({"id": x.id, "light": light, "html": template.render(x=x, v=view, light=light, chat=chat, llm_ready=ready, body=writing.html(said(x)) if x.role == "assistant" else None)})
    now = s.exec(select(ChatItem).where(ChatItem.chat_id == chat_id, ChatItem.status == "running", ChatItem.name != "plan").order_by(ChatItem.id)).first()
    return {"rev": chat.rev, "state": chat.state, "title": chat.title, "changed": 0 if chat.state == "working" else request.app.state.chats.changed(chat_id), "folder": chat.repo_dir or "", "items": items,
            "plan": env.get_template("_chat_plan.html").render(chat=chat, now=now, flow=flowing.flow(chat, request.app.state.chats._items(chat_id))) if rev < chat.rev else None}


def live(s, store: Store, x: ChatItem) -> dict:
    """What can have changed since the tool ran: pictures, approvals, removed screens."""
    kind = x.view.get("need") or x.view.get("kind")
    if kind == "run":
        return {"rows": [{**r, "images": {side: image_url_of(r, side) for side in ("design", "device")}} for r in x.view["rows"]]}
    if kind == "handoff":
        return {"words": handoff.text(x.view["found"])}  # in the language of who looks at it
    if kind not in ("screens", "review"):
        return {}
    project = s.get(Project, x.view.get("project"))
    if not project:
        return {"rows": [], "gone": True}
    try:
        config = workflow.config_of(project)
        known = {row.name: row for row in screens_of(s, project.id)}
        rows = []
        for name in x.view["screens"]:
            row = known.get(name)
            design = row and latest_design(s, row.id)
            if not design:
                rows.append({"name": name, "state": "removed"})
                continue
            behaviour = cases.behaviour(config, name) if config else []
            mark = project.approved.get(f"cases:{name}") or {}
            fresh = mark.get("hash") == cases.content_hash(behaviour)
            rows.append({"name": name, "image_url": f"/designs/{design.id}/image", "shape": views.shape(*workflow.image_size(store.design_file(design.id))), "behaviour": behaviour,
                         "seen": cases.content_hash(behaviour), "url": f"/projects/{project.id}/cases?screen={name}",
                         "state": "waiting" if not fresh else "noted" if mark.get("notes") else "approved", "note": " ".join(mark.get("notes", {}).values()) if fresh else "", "by": mark.get("by"), "auto": bool(mark.get("auto")), "warnings": mark.get("warnings") or []})
        return {"rows": rows, "left": sum(r["state"] == "waiting" for r in rows)}
    except (UserError, OSError, ValueError) as e:
        return {"rows": [], "problem": str(e)}


def image_url_of(row: dict, side: str) -> str | None:
    """`row`: of the view of a run, with the page of the screen in `url`."""
    parts = row["url"].split("/")
    return f"/run-screens/{parts[4]}/{side}.png" if len(parts) == 5 else None
