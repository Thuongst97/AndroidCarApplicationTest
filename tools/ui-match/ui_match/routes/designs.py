"""Designs and quick captures, and the images of both."""
from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import FileResponse

from ..models import Capture, Design, Project
from ..services import token, workflow
from ..services.figma import FigmaError, parse_link
from ..services.normalize import frame_dp, px_to_dp
from ..services.report import when
from ..store import MAX_UPLOAD, UserError, add_capture, add_design, latest_capture, latest_design, parse_spec, read_json, screen_named, screens_of
from .common import S, St, devices, find, go, page, project_info, wants_json

router = APIRouter()


def size_warning(project: Project, w: float, h: float, capture: Capture | None) -> str | None:
    if not capture:
        return None
    insets = {k: project.insets.get(k, 0) for k in ("top", "bottom", "left", "right")}
    cw, ch = px_to_dp(capture.width_px, capture.density_dpi), px_to_dp(capture.height_px, capture.density_dpi)
    if abs(w - insets["left"] - insets["right"] - cw) <= 1 and abs(h - insets["top"] - insets["bottom"] - ch) <= 1:
        return None
    return f"Frame {w:g} × {h:g} dp không khớp màn hình device {cw:g} × {ch:g} dp."


def design_row(store, s, project: Project, screen) -> dict | None:
    d, capture = latest_design(s, screen.id), latest_capture(s, screen.id)
    if not d:
        return None
    warning = None
    if d.has_spec:
        spec = read_json(store.design_file(d.id, "json"))
        w, h = frame_dp(spec, project.density_dpi or 160)
        size, warning = f"{w:g} × {h:g} dp", size_warning(project, w, h, capture)
    else:
        w, h = workflow.image_size(store.design_file(d.id))
        size = f"{w} × {h} px"
        if capture and abs((w / h) / (capture.width_px / capture.height_px) - 1) > 0.01 and not project.insets:
            warning = f"Tỷ lệ ảnh khác màn hình device ({capture.width_px} × {capture.height_px} px)."
    return {"screen_id": screen.name, "version": d.version, "has_spec": d.has_spec, "size": size, "when": when(d.created),
            "image_url": f"/designs/{d.id}/image", "warning": warning}


@router.get("/projects/{project_id}/designs")
def designs(request: Request, project_id: int, s: S, store: St, tab: str = "figma"):
    project = find(s, Project, project_id)
    rows = [r for x in screens_of(s, project.id) if (r := design_row(store, s, project, x))]
    link = f"https://www.figma.com/design/{project.figma_file}" if project.figma_file else None
    return page(request, "designs.html", project=project, page="designs", tab="upload" if tab == "upload" else "figma", screens=rows,
                link=link, token={"saved": bool(token.get()), "where": token.where()})


@router.post("/projects/{project_id}/designs/upload")
async def upload(request: Request, project_id: int, s: S, store: St, screen_id: Annotated[str, Form()], image: Annotated[UploadFile, File()],
                 spec: Annotated[UploadFile | None, File()] = None):
    project = find(s, Project, project_id)
    png = await image.read(MAX_UPLOAD + 1)
    raw = await spec.read(MAX_UPLOAD + 1) if spec and spec.filename else None
    screen = screen_named(s, project.id, screen_id.strip(), create=True)
    data = parse_spec(raw) if raw else None
    if data and data.get("screen_id") != screen.name:
        raise UserError(f"Spec này là của screen “{data.get('screen_id')}”, không phải “{screen.name}”.")
    config = workflow.config_of(project)
    if config and config.screen(screen.name):
        raise UserError("Screen này nằm trong screens.yaml nên thiết kế phải lấy bằng Figma token. Đặt tên khác để so nhanh bằng ảnh.")
    design = add_design(store, s, screen, png, data, "upload")
    s.commit()
    return {"design_id": design.id, "version": design.version} if wants_json(request) else go(f"/projects/{project.id}/designs?tab=upload")


@router.post("/projects/{project_id}/designs/figma-check")
def figma_check(request: Request, project_id: int, s: S, link: Annotated[str, Form()], new_token: Annotated[str, Form(alias="token")] = ""):
    project = find(s, Project, project_id)
    context = {"project": project_info(project), "link": link}
    value = new_token.strip()
    try:
        if not value and not token.get():
            raise FigmaError("Chưa có token.", "Dán token Figma vào ô bên trên.")
        key, node = parse_link(link)
        frames = request.app.state.figma(value or None).frames(key)
        if value:
            token.save(value)  # only a token that works
        project.figma_file = key
        s.add(project)
        s.commit()
        known = {x.figma_node: x.name for x in screens_of(s, project.id) if x.figma_node}
        config = workflow.config_of(project)
        capture = next((c for x in screens_of(s, project.id) if (c := latest_capture(s, x.id))), None)
        scale = (project.density_dpi or 160) / 160 if project.frame_unit == "px" else 1
        for f in frames:
            f["screen_id"] = known.get(f["node_id"]) or re.sub(r"[^a-z0-9]+", "_", f["name"].lower()).strip("_")[:80] or "screen"
            f["checked"] = f["node_id"] in known if known else f["node_id"] == node
            f["warning"] = size_warning(project, f["w"] / scale, f["h"] / scale, capture)
        context |= {"frames": frames, "file_key": key, "check": {"kind": "good", "title": f"Đọc được file, có {len(frames)} frame.",
                    "text": "Các screen trong screens.yaml đã được chọn sẵn." if config else ""}}
    except FigmaError as e:
        context["check"] = {"kind": "bad", "title": e.title, "text": e.help_text}
    context["token"] = {"saved": bool(token.get()), "where": token.where()}
    return page(request, "_figma.html", **context)


@router.post("/projects/{project_id}/designs/figma-sync")
async def figma_sync(request: Request, project_id: int, s: S, store: St):
    from starlette.concurrency import run_in_threadpool
    project = find(s, Project, project_id)
    form = await request.form()
    chosen = {}
    for node in form.getlist("node"):
        name = str(form.get(f"screen_{node}", "")).strip()
        if name in chosen:
            raise UserError(f"Hai frame cùng dùng tên screen “{name}”.")
        chosen[name] = str(node)
    done = await run_in_threadpool(workflow.sync, store, s, project, request.app.state.figma(), chosen, str(form.get("file_key") or "") or None)
    if project.repo_dir:
        workflow.gen(s, project)
    s.commit()
    return {"designs": [d.id for d in done]} if wants_json(request) else go(f"/projects/{project.id}/designs")


@router.get("/designs/{design_id}/image")
def design_image(design_id: int, s: S, store: St):
    return FileResponse(store.design_file(find(s, Design, design_id).id), media_type="image/png")


# ---- Capture ---------------------------------------------------------------------------------------------------

def shot(store, s, project: Project, name: str | None) -> dict | None:
    screen = next((x for x in screens_of(s, project.id) if x.name == name), None)
    c = latest_capture(s, screen.id) if screen else None
    if not c:
        return None
    row = design_row(store, s, project, screen)
    return {"screen_id": screen.name, "when": when(c.created), "elements": c.elements, "image_url": f"/captures/{c.id}/image",
            "source": "Compose test" if c.source == "compose_test" else "chụp nhanh", "warning": row and row["warning"]}


@router.get("/projects/{project_id}/capture")
def capture_page(request: Request, project_id: int, s: S, store: St, screen: str | None = None):
    project = find(s, Project, project_id)
    names = [x.name for x in screens_of(s, project.id)]
    current = screen if screen in names else names[0] if names else None
    found, problem = devices(request)
    return page(request, "capture.html", project=project, page="capture", screens=names, current=current, devices=found, device_error=problem,
                shot=shot(store, s, project, current))


@router.get("/devices")
def get_devices(request: Request):
    found, problem = devices(request)
    if "hx-request" in request.headers:
        return page(request, "_devices.html", devices=found, device_error=problem)
    return {"devices": found, "error": problem}


@router.post("/projects/{project_id}/captures")
async def capture(request: Request, project_id: int, s: S, store: St):
    from starlette.concurrency import run_in_threadpool
    project = find(s, Project, project_id)
    form = await request.form()
    context = {"project": project_info(project)}
    try:
        serial = str(form.get("serial") or "")
        if not serial:
            raise UserError("Chưa chọn device.")
        screen = screen_named(s, project.id, str(form.get("screen_id") or ""))
        display = str(form.get(f"display_{serial}") or "") or None

        def take():
            device = request.app.state.device_factory(serial)
            info = device.info()
            first = display is None or not info.displays or display == info.displays[0]["id"]
            return info, device.capture(screen.name, display if len(info.displays) > 1 else None, first)
        info, (png, data) = await run_in_threadpool(take)
        row = add_capture(store, s, screen, png, data, device=info.model, build=info.build)
        s.commit()
        context["shot"] = shot(store, s, project, screen.name)
        if wants_json(request):
            return {"capture_id": row.id}
    except Exception as e:
        if wants_json(request):
            raise
        context["shot_error"] = str(e)
    return page(request, "_shot.html", **context)


@router.get("/captures/{capture_id}/image")
def capture_image(capture_id: int, s: S, store: St):
    return FileResponse(store.capture_file(find(s, Capture, capture_id).id), media_type="image/png")
