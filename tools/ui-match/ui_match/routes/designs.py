"""Designs and quick captures, and the images of both."""
from __future__ import annotations

import io
import re
import time
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response

from ..i18n import t
from ..models import Capture, Design, Project
from ..services import assets, cases, design, exported, pick, pipeline, progress, region, review, start, token, workflow
from ..services import devices as book
from ..services.approvals import digest
from ..services.device import DeviceError
from ..services.figma import FigmaError, parse_links
from ..services.normalize import background_of, frame_dp, px_to_dp
from ..services.report import when
from ..store import MAX_UPLOAD, UserError, Store, add_capture, add_design, latest_capture, latest_design, parse_spec, read_json, screen_named, screens_of
from .. import views
from .common import S, Sent, St, chosen_frames, devices, find, go, page, picture, project_info, statuses, wants_json

router = APIRouter()


def size_warning(project: Project, w: float, h: float, capture: Capture | None) -> str | None:
    if not capture:
        return None
    insets = {k: project.insets.get(k, 0) for k in ("top", "bottom", "left", "right")}
    cw, ch = px_to_dp(capture.width_px, capture.density_dpi), px_to_dp(capture.height_px, capture.density_dpi)
    if abs(w - insets["left"] - insets["right"] - cw) <= 1 and abs(h - insets["top"] - insets["bottom"] - ch) <= 1:
        return None
    return f"Khung {w:g} × {h:g} dp không khớp màn hình thiết bị {cw:g} × {ch:g} dp."


def unused(name: str, used: set[str]) -> str:
    """Several frames often have the same name."""
    found, n = name, 2
    while found in used:
        found, n = f"{name[:76]}_{n}", n + 1
    return found


def design_row(store, s, project: Project, screen) -> dict | None:
    d, capture = latest_design(s, screen.id), latest_capture(s, screen.id)
    if not d:
        return None
    warning = None
    if d.has_spec:
        spec = read_json(store.design_file(d.id, "json"))
        w, h = frame_dp(spec, project.density_dpi or 160)
        size, warning = f"{w:g} × {h:g} dp", None if background_of(spec) else size_warning(project, w, h, capture)
        wide, tall = workflow.image_size(store.design_file(d.id))
        if not warning and capture and wide < w * capture.density_dpi / 160 * 0.95:
            warning = f"Ảnh Figma chỉ có {wide} × {tall} px, ít chi tiết hơn màn hình thiết bị nên so sánh kém chính xác. Đọc lại màn hình này từ Figma để có ảnh rõ hơn."
    else:
        w, h = workflow.image_size(store.design_file(d.id))
        size = f"{w} × {h} px"
        if capture and abs((w / h) / (capture.width_px / capture.height_px) - 1) > 0.01 and not project.insets:
            warning = f"Tỷ lệ ảnh khác màn hình thiết bị ({capture.width_px} × {capture.height_px} px)."
    return {"screen_id": screen.name, "version": d.version, "has_spec": d.has_spec, "size": size, "when": when(d.created),
            "image_url": f"/designs/{d.id}/image", "warning": warning, "shape": views.shape(w, h)}


@router.get("/projects/{project_id}/designs")
def designs(request: Request, project_id: int, s: S, store: St, tab: str = "figma"):
    project = find(s, Project, project_id)
    rows = [r for x in screens_of(s, project.id) if (r := design_row(store, s, project, x))]
    link = f"https://www.figma.com/design/{project.figma_file}" if project.figma_file else None
    return page(request, "designs.html", project=project, page="designs", updates=last_check(store, project), tab=tab if tab in ("upload", "plugin") else "figma", screens=rows,
                link=link, token={"saved": bool(token.get(request.app.state.store)), "where": token.where()})


@router.post("/projects/{project_id}/designs/upload")
def upload(request: Request, project_id: int, s: S, store: St, screen_id: Annotated[str, Form()], image: Annotated[UploadFile, File()],
                 spec: Annotated[UploadFile | None, File()] = None):
    project = find(s, Project, project_id)
    png = image.file.read(MAX_UPLOAD + 1)
    raw = spec.file.read(MAX_UPLOAD + 1) if spec and spec.filename else None
    screen = screen_named(s, project.id, screen_id.strip(), create=True)
    data = parse_spec(raw) if raw else None
    if data and data.get("screen_id") != screen.name:
        raise UserError(f"Thông số này là của màn hình “{data.get('screen_id')}”, không phải “{screen.name}”.")
    config = workflow.config_of(project)
    if config and config.screen(screen.name):
        raise UserError("Màn hình này nằm trong screens.yaml nên thiết kế phải lấy bằng token Figma. Đặt tên khác để so nhanh bằng ảnh.")
    design = add_design(store, s, screen, png, data, "upload")
    s.commit()
    return {"design_id": design.id, "version": design.version} if wants_json(request) else go(f"/projects/{project.id}/designs?tab=upload")


def _holds(a: dict, b: dict) -> bool:
    return a["x"] <= b["x"] and a["y"] <= b["y"] and a["x"] + a["w"] >= b["x"] + b["w"] and a["y"] + a["h"] >= b["y"] + b["h"]


def frame_choice(frames: list[dict], linked: str | None, inside: str, *, in_repo: bool, project: Project | None = None, known: dict | None = None,
                 parts: set | None = None, capture: Capture | None = None, exact: bool = False) -> dict:
    """What the list of frames and the pictures to choose from show. `known`: node id -> screen of the project. `exact`: a person named these frames."""
    known, parts = known or {}, parts or set()
    scale = (project.density_dpi or 160) / 160 if project and project.frame_unit == "px" else 1
    sizes = [(capture.width_px / capture.density_dpi * 160 * scale, capture.height_px / capture.density_dpi * 160 * scale), (capture.width_px, capture.height_px)] if capture else []
    nodes, suggested = {None, *(f["node_id"] for f in frames), *(f["page"] for f in frames)}, set()
    start.arrange(frames, sizes)
    # Looking further into one frame leaves the choice for the others as it was.
    for node in [*([] if known else [linked]), *([inside] if inside else [])]:
        if not exact and node in nodes and any(f["type"] in start.WHOLE or f["node_id"] == node for f in frames):
            suggested |= {f["node_id"] for f in start.choose(frames, node, [], False, sizes)[0]}
    large, used = [] if exact else start.designs(frames, sizes), set(known.values())
    small = {f["node_id"] for f in start.exact(frames) if f["component"]} if exact else set()
    unclear = {f["node_id"] for f in large if not f.get("board")}  # no screen recognised: show everything
    if not inside:
        suggested -= unclear  # a title, a table and many screens in one: a person says what is a screen
    by_node = {f["node_id"]: f for f in frames}
    for node, name in known.items():  # what a person drew before
        if (drawn := region.parse(node)) and (top := by_node.get(drawn.node)):
            frames.insert(frames.index(top) + 1, {**{k: top[k] for k in ("page",)}, "node_id": node, "name": name, "type": "REGION", "parent": top["node_id"], "screen": True, "drawn": True,
                                                  "x": top["x"] + drawn.x, "y": top["y"] + drawn.y, "w": round(drawn.width), "h": round(drawn.height), "on": (drawn.w, drawn.h)})
    for f in frames:
        f["screen_id"] = known.get(f["node_id"]) or (start.screen_id(f["name"], used) if in_repo else unused(start.slug(f["name"]) or "screen", used))
        used.add(f["screen_id"])
        # A large frame that was taken as one screen before: its screens instead.
        f["checked"] = exact or f["node_id"] in known and not f.get("board") or f["node_id"] in suggested or bool(f.get("screen")) and f["parent"] in known
        f["shown"] = not f.get("parent") or f["checked"] or bool(f.get("screen")) or f["parent"] in unclear
        f["inside"] = sum(x.get("parent") == f["node_id"] for x in frames)
        f["screens"] = sum(x.get("parent") == f["node_id"] and bool(x.get("screen")) for x in frames)
        f["component"] = known[f["node_id"]] in parts if f["node_id"] in known else f["node_id"] in small if exact else start.is_component(f, frames)
        f["warning"] = None if f["component"] and in_repo or not project else size_warning(project, f["w"] / scale, f["h"] / scale, capture)
    counts = Counter((f["w"], f["h"]) for f in frames if f["type"] != "COMPONENT" and max(f["w"], f["h"]) >= start.SCREEN_LONG)
    checked = {(f["w"], f["h"]) for f in frames if f["checked"]}
    pictures = []
    display = (round(sizes[0][0]), round(sizes[0][1])) if sizes else None
    for f in large:
        items = sorted((x for x in frames if x.get("parent") == f["node_id"]), key=lambda x: -x["w"] * x["h"])  # the small ones on top
        screen = max((x["w"] for x in items if x.get("screen")), default=f["w"] / 3)
        screens = [x for x in items if x.get("screen")]
        for x in items:  # popups and buttons beside the screens can be chosen on the picture at once
            x["beside"] = bool(screens) and not x.get("screen") and not any(_holds(a, b) for y in screens for a, b in ((x, y), (y, x)))
        pictures.append({"frame": f, "part": round(max(1, f["w"] / screen), 3), "longest": max(f["w"], f["h"]), "guides": f.pop("guides", None) or {"boxes": [], "texts": []},
                         "drawn_as": display or (max(((x["w"], x["h"]) for x in screens if not x.get("drawn")), default=None)) or (1920, 720),
                         "marks": [{"frame": x, "left": round((x["x"] - f["x"]) / f["w"] * 100, 3), "top": round((x["y"] - f["y"]) / f["h"] * 100, 3),
                                    "width": round(x.get("on", (x["w"], 0))[0] / f["w"] * 100, 3), "height": round(x.get("on", (0, x["h"]))[1] / f["h"] * 100, 3)} for x in items]})
    shown = {x for p in pictures for x in [p["drawn_as"]]} | start.DISPLAYS
    return {"displays": sorted(shown), "frames": frames, "known": known, "in_repo": in_repo, "pictures": pictures, "unclear": unclear, "stamp": time.time_ns() // 1_000_000,
            "sizes": [{"w": w, "h": h, "n": n, "on": checked == {(w, h)}} for (w, h), n in counts.most_common(12)]}


def read_frames(request: Request, link: str, value: str, inside: str) -> tuple[str, str | None, list[dict], bool]:
    """The last value: a person named each of the frames with its own link."""
    store = request.app.state.store
    if not value and not token.get(store):
        raise FigmaError("Chưa có token.", "Dán token Figma vào ô bên trên.")
    key, nodes, several = parse_links(link)
    node, client = nodes[0] if nodes else None, request.app.state.figma(value or None)
    frames = client.exactly(key, nodes) if several else client.frames(key, inside or node, deep=bool(inside))
    if value:
        token.save(store, value)  # only a token that works
    for old in store.overviews(key):  # the design may have changed
        old.unlink(missing_ok=True)
    return key, node, frames, several


@router.post("/projects/{project_id}/designs/figma-check")
def figma_check(request: Request, project_id: int, s: S, link: Annotated[str, Form()], new_token: Annotated[str, Form(alias="token")] = "",
                inside: Annotated[str, Form()] = ""):
    """`inside`: the id of a frame to look further into."""
    project = find(s, Project, project_id)
    context = {"project": project_info(project), "link": link, "check_url": f"/projects/{project_id}/designs/figma-check"}
    try:
        key, node, frames, several = read_frames(request, link, new_token.strip(), inside)
        project.figma_file = key
        s.add(project)
        s.commit()
        known = {x.figma_node: x.name for x in screens_of(s, project.id) if x.figma_node}
        config = workflow.config_of(project)
        parts = {x.id for x in config.screens if x.component} if config else set()
        capture = next((c for x in screens_of(s, project.id) if x.name not in parts and (c := latest_capture(s, x.id))), None)
        context |= frame_choice(frames, node, inside, in_repo=bool(config), project=project, known=known, parts=parts, capture=capture, exact=several)
        context |= {"file_key": key, "take_url": f"/projects/{project_id}/designs/figma-sync",
                    "check": {"kind": "good", "title": f"Đọc được tệp, có {sum(not f.get('parent') for f in frames)} khung.",
                              "text": "Mỗi liên kết là một màn hình, tất cả đã được chọn." if several else "Các màn hình trong screens.yaml đã được chọn sẵn." if config else ""}}
    except FigmaError as e:
        context["check"] = {"kind": "bad", "title": e.title, "text": e.help_text}
    context["token"] = {"saved": bool(token.get(request.app.state.store)), "where": token.where()}
    return page(request, "_figma.html", **context)


@router.post("/projects/new/frames")
def new_project_frames(request: Request, link: Annotated[str, Form()], repo_dir: Annotated[str, Form()] = "", title: Annotated[str, Form()] = "",
                       inside: Annotated[str, Form()] = ""):
    """The same choice for a project that does not exist yet."""
    context = {"link": link, "check_url": "/projects/new/frames", "carry": {"link": link, "repo_dir": repo_dir, "title": title}}
    try:
        key, node, frames, several = read_frames(request, link, "", inside)
        context |= {**frame_choice(frames, node, inside, in_repo=bool(repo_dir), exact=several), "file_key": key, "take_url": "/projects"}
    except FigmaError as e:
        context["check"] = {"kind": "bad", "title": e.title, "text": e.help_text}
    return page(request, "_figma.html", **context)


@router.get("/figma/{file_key}/overview")
def overview(request: Request, store: St, file_key: str, node: str, longest: float):
    if not re.fullmatch(r"[A-Za-z0-9]{1,100}", file_key) or not re.fullmatch(r"[A-Za-z0-9:;\-]{1,200}", node):
        raise UserError("Liên kết Figma không đúng.")
    file = store.overview_file(file_key, node)
    if not file.is_file():
        part = file.with_suffix(f".{time.time_ns()}")
        part.write_bytes(request.app.state.figma().overview(file_key, node, longest))
        part.replace(file)
    return FileResponse(file, media_type="image/png")


@router.post("/projects/{project_id}/designs/figma-sync")
def figma_sync(request: Request, project_id: int, s: S, store: St, form: Sent):
    project = find(s, Project, project_id)
    chosen = {f["screen_id"]: f["node_id"] for f in chosen_frames(form)}
    key, client = str(form.get("file_key") or "") or None, request.app.state.figma()
    with progress.track(str(form.get("progress") or "")):
        if project.repo_dir and key and chosen:  # also declares new screens and generates their tests
            start.from_frames(store, s, Path(project.repo_dir), client, key, chosen_frames(form))
            done = [latest_design(s, screen_named(s, project.id, name).id) for name in chosen]
        else:
            done = workflow.sync(store, s, project, client, chosen, key)
    s.commit()
    url = f"/projects/{project.id}/cases"
    return {"designs": [d.id for d in done], "url": url} if wants_json(request) else go(url)


@router.post("/projects/{project_id}/designs/exported")
def take_exported(request: Request, project_id: int, s: S, store: St, design: Annotated[UploadFile, File()], progress_key: Annotated[str, Form(alias="progress")] = ""):
    """The file of the Figma plugin: every screen in it, new or known."""
    project = find(s, Project, project_id)
    with progress.track(progress_key):
        progress.report("read")
        made = exported.read(design.file)
        frames = start.exact(made.frames)
        if project.repo_dir:
            names = start.from_frames(store, s, Path(project.repo_dir), made, made.key, frames)["ids"]
        else:
            known = {x.figma_node: x.name for x in screens_of(s, project.id) if x.figma_node} if project.figma_file in (None, made.key) else {}
            used = {x.name for x in screens_of(s, project.id)}
            chosen = {}
            for f in frames:
                name = known.get(f["node_id"]) or start.screen_id(f["name"], used)
                used.add(name)
                chosen[name] = f["node_id"]
            workflow.sync(store, s, project, made, chosen, made.key)
            names = list(chosen)
    done = [latest_design(s, screen_named(s, project.id, name).id).id for name in names]
    s.commit()
    url = f"/projects/{project.id}/cases"
    return {"designs": done, "url": url} if wants_json(request) else go(url)


@router.get("/ui-match-figma-plugin.zip")
def plugin():
    """The plugin to import in Figma: Plugins, Development, Import plugin from manifest."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(exported.PLUGIN.iterdir()):
            z.writestr(f"ui-match-figma-plugin/{path.name}", path.read_bytes())
    return Response(out.getvalue(), media_type="application/zip", headers={"Content-Disposition": 'attachment; filename="ui-match-figma-plugin.zip"'})


def last_check(store: Store, project: Project) -> dict | None:
    file = store.dir / "overviews" / f"updates-{project.id}.json"
    return {**read_json(file), "when": when(datetime.fromtimestamp(file.stat().st_mtime, timezone.utc))} if file.is_file() else None


@router.post("/projects/{project_id}/designs/updates")
def check_updates(request: Request, project_id: int, s: S, store: St, progress_key: Annotated[str, Form(alias="progress")] = ""):
    """What is different in Figma. Changes nothing."""
    project = find(s, Project, project_id)
    with progress.track(progress_key):
        design.save_report(store, project, design.check(store, project, request.app.state.figma()))
    url = f"/projects/{project.id}/designs"
    return {"url": url} if wants_json(request) else go(url)


@router.post("/projects/{project_id}/designs/updates/apply")
def apply_updates(request: Request, project_id: int, s: S, store: St, screen: Annotated[list[str], Form()] = (), progress_key: Annotated[str, Form(alias="progress")] = ""):
    project = find(s, Project, project_id)
    if not screen:
        raise UserError("Chưa chọn màn hình nào.")
    with progress.track(progress_key):
        design.update(store, s, project, request.app.state.figma(), dict.fromkeys(screen))
    s.commit()
    url = f"/projects/{project.id}/pipeline"
    return {"url": url} if wants_json(request) else go(url)


@router.get("/progress/{key}")
def progress_of(key: str):
    """The page asks for this while it waits for a slow form."""
    return progress.of(key)


@router.get("/designs/{design_id}/image")
def design_image(request: Request, design_id: int, s: S, store: St):
    return picture(request, store.design_file(find(s, Design, design_id).id))


# ---- Test cases ------------------------------------------------------------------------------------------------

MANY = {"approved": "Đã duyệt {} màn hình.", "noted": "Đã gửi góp ý cho {} màn hình.", "deleted": "Đã xóa {} ca kiểm thử."}


@router.get("/projects/{project_id}/cases")
def cases_page(request: Request, project_id: int, s: S, store: St, screen: str | None = None, sent: str | None = None):
    """What each screen must look like and do. Needs only the design, not the app."""
    project = find(s, Project, project_id)
    found = {x.name: (x, d) for x in screens_of(s, project.id) if (d := latest_design(s, x.id))}
    config = workflow.config_of(project)
    rows = statuses(store, s, project)
    steps = {r["screen_id"]: r for r in rows}
    marks = {n: "wait" if steps.get(n, {}).get("next_step") == "review_cases" else "notes" if steps.get(n, {}).get("next_step") == "edit_cases"
             else "done" if f"cases:{n}" in project.approved else "wait" for n in found}
    current = screen if screen in found else next((n for n in found if marks[n] == "wait"), next(iter(found), None))
    case = None
    if current:
        row, design = found[current]
        case = {"image_url": f"/designs/{design.id}/image", "version": design.version, "rows": [], "behaviour": [], "review": None}
        w, h = workflow.image_size(store.design_file(design.id))
        if spec := workflow.screen_design(store, project, design):
            w, h = frame_dp(spec, project.density_dpi or 160)
            case["width"] = w
            case["size"] = f"{w:g} × {h:g} dp"
            case["rows"] = [{**e, "n": n, "box": views.box(e["bounds"], w, h), "css": views.css(e["color"])} for n, e in enumerate(cases.expected(spec), 1)]
        case["shape"] = views.shape(w, h)
        case["behaviour"] = behaviour = cases.behaviour(config, current) if config else []
        case["review"] = cases.review_of(project, current, behaviour)
        if case["review"]["state"] == "notes":  # also of a screen that is not in screens.yaml
            marks[current] = "notes"
        case["seen"], case["mark"] = cases.content_hash(behaviour), marks[current]
        case["assets"] = assets.listed(config, current) if config else []
    left = sum(m == "wait" for m in marks.values())
    agent = agent_waits(request, project.id)
    results = {n: (last := pipeline.latest_result(s, x)) and last[1].status for n, (x, _) in found.items()}
    flash = {}
    result, _, name = (sent or "").partition(":")
    if name in found and result in ("ok", "notes"):
        text = f"Đã duyệt {name}." if result == "ok" else f"Đã gửi góp ý cho {name}. Nhắn trợ lý sửa ca kiểm thử."
        if result == "ok" and not left:
            text = f"Đã duyệt {name}, không còn màn hình nào chờ duyệt. Trợ lý tự làm tiếp." if agent else f"Đã duyệt {name}, không còn màn hình nào chờ duyệt. Nhắn trợ lý làm tiếp."
        elif result == "notes" and agent:
            text = f"Đã gửi góp ý cho {name}. Duyệt nốt các màn hình còn lại, rồi trợ lý sửa." if left else f"Đã gửi góp ý cho {name}. Trợ lý tự sửa rồi hỏi lại."
        flash = {"flash": {"kind": "good", "text": text}}
    elif result in MANY and name.isdigit():
        flash = {"flash": {"kind": "good", "text": MANY[result].format(name)}}
    seen = {n: cases.content_hash(cases.behaviour(config, n) if config else []) for n in found}
    return page(request, "cases.html", seen=seen, steps=rows, project=project, page="cases", marks=marks, current=current, case=case, left=left, results=results, agent=agent and left, state=state_of(store, s, project, config), **flash)


def state_of(store: Store, s, project: Project, config) -> str:
    """Changes when there is something else to see on the page Test case."""
    seen = [(x.name, (d := latest_design(s, x.id)) and d.id, project.approved.get(f"cases:{x.name}"), config and cases.content_hash(cases.behaviour(config, x.name))) for x in screens_of(s, project.id)]
    index = config and config.dir / "assets" / "index.json"
    return digest([seen, index.read_text(encoding="utf-8") if index and index.is_file() else ""])


@router.get("/projects/{project_id}/cases/state")
def cases_state(request: Request, project_id: int, s: S, store: St):
    """An open page asks for this every few seconds."""
    project = find(s, Project, project_id)
    request.app.state.watched[project_id] = time.monotonic()
    return {"state": state_of(store, s, project, workflow.config_of(project)), "agent": agent_waits(request, project_id)}


@router.get("/projects/{project_id}/assets/{name}")
def asset_file(request: Request, project_id: int, name: str, s: S):
    config = workflow.config_of(find(s, Project, project_id))
    if not config or not assets.FILE.fullmatch(name) or not (path := config.dir / "assets" / name).is_file():
        raise HTTPException(404, t("Không tìm thấy."))
    return picture(request, path)


def agent_waits(request: Request, project_id: int) -> bool:
    return time.monotonic() - request.app.state.agents.get(project_id, -99) < 8


@router.get("/health")
def health(request: Request, store: St, project: int = 0, waiting: bool = False):
    """`ui-match review` finds the web app with this, and says that an agent waits."""
    if waiting:
        request.app.state.agents[project] = time.monotonic()
    return {"app": "ui-match", "data": review.mark(store), "watched": time.monotonic() - request.app.state.watched.get(project, -99) < 12}


@router.post("/projects/{project_id}/cases")
def decide_many(request: Request, project_id: int, s: S, store: St, form: Sent):
    """The same decision for every ticked screen. `action`: approved, noted (with `note`) or deleted."""
    project, action = find(s, Project, project_id), str(form.get("action") or "")
    screens = [screen_named(s, project.id, n) for n in dict.fromkeys(map(str, form.getlist("screen")))]
    if not screens or action not in MANY:
        raise UserError("Chưa chọn màn hình nào.")
    note = str(form.get("note") or "").strip()
    if action == "noted" and not note:
        raise UserError("Ghi chỗ sai vào ô góp ý, để trợ lý biết cần sửa gì.")
    if action == "deleted":
        config = workflow.config_of(project)
        if config and {x.id for x in config.screens} <= {x.name for x in screens}:  # before anything is gone
            raise UserError(pick.LAST)
        for screen in screens:
            pick.drop(store, s, project, screen)
    else:
        for screen in screens:
            workflow.review_cases(store, s, project, screen, str(form.get("by") or ""), {"": note} if action == "noted" else {}, str(form.get(f"seen_{screen.name}") or ""))
        s.commit()
    url = f"/projects/{project.id}/cases?sent={action}:{len(screens)}"
    return {"url": url, action: len(screens)} if wants_json(request) else go(url)


@router.post("/projects/{project_id}/cases/{screen}")
def review_cases(request: Request, project_id: int, screen: str, s: S, store: St, form: Sent):
    project = find(s, Project, project_id)
    notes = {k.removeprefix("note_"): str(v) for k, v in form.items() if k.startswith("note_")}
    if form.get("decision") == "no" and not any(v.strip() for v in notes.values()):
        raise UserError("Ghi chỗ sai vào ô góp ý, để trợ lý biết cần sửa gì.")
    ok = workflow.review_cases(store, s, project, screen_named(s, project.id, screen), str(form.get("by") or ""), notes, str(form.get("seen") or ""))
    s.commit()
    if wants_json(request):
        return {"approved": ok}
    # Straight on to the next screen that waits.
    return go(f"/projects/{project.id}/cases?sent={'ok' if ok else 'notes'}:{screen}")


@router.post("/projects/{project_id}/cases/{screen}/drop")
def drop_screen(request: Request, project_id: int, screen: str, s: S, store: St):
    """A person does not need this screen. An agent often takes one too many from a large design."""
    project = find(s, Project, project_id)
    pick.drop(store, s, project, screen_named(s, project.id, screen))
    url = f"/projects/{project.id}/cases"
    return {"url": url} if wants_json(request) else go(url)


# ---- Capture ---------------------------------------------------------------------------------------------------

def shot(store, s, project: Project, name: str | None) -> dict | None:
    screen = next((x for x in screens_of(s, project.id) if x.name == name), None)
    c = latest_capture(s, screen.id) if screen else None
    if not c:
        return None
    row = design_row(store, s, project, screen)
    return {"screen_id": screen.name, "when": when(c.created), "elements": c.elements, "image_url": f"/captures/{c.id}/image",
            "source": "Compose test" if c.source == "compose_test" else "chụp nhanh", "warning": row and row["warning"], "shape": views.shape(c.width_px, c.height_px)}


@router.get("/projects/{project_id}/device")
def device_page(request: Request, project_id: int, s: S, store: St, screen: str | None = None):
    project = find(s, Project, project_id)
    names = [x.name for x in screens_of(s, project.id)]
    current = screen if screen in names else names[0] if names else None
    found, problem = devices(request)
    starting = [x for x in connected(request) if x not in {d["serial"] for d in found}]
    chosen = project.device or next(iter([*(d["serial"] for d in found), *starting]), None)
    return page(request, "device.html", project=project, page="device", screens=names, current=current, device_error=problem,
                devices=book.listed(store, found, starting, chosen), removed=book.removed(store), chosen=chosen,
                connected=sorted([*(d["serial"] for d in found), *starting]), info=next((d for d in found if d["serial"] == chosen), None),
                shot=shot(store, s, project, current))


def connected(request: Request) -> list[str]:
    try:
        away = book.removed(request.app.state.store)
        return [x for x in request.app.state.serials() if x not in away]
    except DeviceError:
        return []


@router.get("/devices")
def get_devices(request: Request):
    """Only the serials: pages ask often, to notice a device that was just connected."""
    return {"serials": connected(request)}


@router.post("/projects/{project_id}/captures")
def capture(request: Request, project_id: int, s: S, store: St, form: Sent):
    project = find(s, Project, project_id)
    context = {"project": project_info(project)}
    try:
        serial = str(form.get("serial") or "")
        if not serial:
            raise UserError("Chưa chọn thiết bị.")
        screen = screen_named(s, project.id, str(form.get("screen_id") or ""))
        display = str(form.get(f"display_{serial}") or "") or None
        device = request.app.state.device_factory(serial)
        info = device.info()
        first = display is None or not info.displays or display == info.displays[0]["id"]
        png, data = device.capture(screen.name, display if len(info.displays) > 1 else None, first, whole=any(project.insets.values()))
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
def capture_image(request: Request, capture_id: int, s: S, store: St):
    return picture(request, store.capture_file(find(s, Capture, capture_id).id))
