"""Projects, Pipeline, Settings, reports list."""
from __future__ import annotations

from pathlib import Path
from typing import Annotated
from urllib.parse import urlencode, urlparse

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from sqlalchemy import func
from sqlmodel import select

from ..i18n import LANGUAGES, script
from ..models import Finding, Project, Run, RunScreen
from ..sample import load_sample
from ..services import approvals, exported, figma, pipeline, progress, runner, start, token, workflow
from ..services.compare_spec import CHECK_TEXT, DEFAULT_THRESHOLDS, limits
from ..services.report import not_checked_count, run_screens, when
from ..store import Store, UserError, create_project, latest_design, screens_of
from .. import views
from .common import S, Sent, St, chosen_frames, find, go, page, project_info, statuses, wants_json

router = APIRouter()


@router.get("/language/{lang}")
def set_language(request: Request, lang: str):
    back = urlparse(request.headers.get("referer", ""))
    response = go((back.path or "/") + (f"?{back.query}" if back.query else ""))
    if lang in LANGUAGES:
        response.set_cookie("language", lang, max_age=365 * 24 * 3600, samesite="strict", httponly=True)
    return response


@router.get("/app.{lang}.js")
def script_file(lang: str):
    return Response(script(lang), media_type="text/javascript", headers={"Cache-Control": "no-cache"})


def run_row(s, run: Run) -> dict:
    rows = run_screens(s, run.id)
    return {"id": run.id, "kind": run.kind, "batch": run.batch, "status": run.status, "result": run.status, "device": run.device, "when": when(run.created),
            "active": run.status in ("QUEUED", "RUNNING"),
            "pass": sum(r.status == "PASS" for r in rows), "fail": sum(r.status == "FAIL" for r in rows),
            "error": sum(r.status == "ERROR" for r in rows)}


def contents(s, p: Project) -> dict:
    """What goes away with a project."""
    return {"screens": len(screens_of(s, p.id)), "runs": s.exec(select(func.count()).select_from(Run).where(Run.project_id == p.id)).one()}


@router.get("/projects")
def projects(request: Request, s: S, store: St, deleted: int = 0):
    rows = []
    for p in s.exec(select(Project).order_by(Project.title)):
        last = s.exec(select(Run).where(Run.project_id == p.id).order_by(Run.id.desc())).first()
        try:
            waiting = sum(r["next_step"] in pipeline.FOR_A_PERSON for r in statuses(store, s, p))
        except (UserError, OSError, ValueError):
            waiting = 0
        shown = [d for x in screens_of(s, p.id) if (d := latest_design(s, x.id))]
        rows.append({**project_info(p), "image_url": f"/designs/{shown[0].id}/image" if shown else None, "package": p.package, **contents(s, p), "waiting": waiting,
                     "last_run": run_row(s, last) if last else None})
    return page(request, "projects.html", projects=rows, **({"flash": {"kind": "good", "text": "Đã xóa dự án."}} if deleted else {}))


@router.get("/projects/new")
def new_project(request: Request, store: St, repo: str = ""):
    return page(request, "project_new.html", has_token=bool(token.get(store)), repo=repo)


@router.get("/projects/new/choose")
def choose_screens(request: Request, link: str, repo_dir: str = "", title: str = ""):
    """A large design holds screens, popups and notes: a person says which of them are test cases."""
    return page(request, "project_choose.html", link=link, repo_dir=repo_dir, title=title)


async def ticked(request: Request) -> list[dict]:
    return chosen_frames(await request.form())


@router.post("/projects")
def post_project(request: Request, s: S, store: St, name: Annotated[str, Form()] = "", title: Annotated[str, Form()] = "",
                 repo_dir: Annotated[str, Form()] = "", link: Annotated[str, Form()] = "", new_token: Annotated[str, Form(alias="token")] = "",
                 progress_key: Annotated[str, Form(alias="progress")] = "", review: Annotated[str, Form()] = "",
                 picked: Annotated[list[dict], Depends(ticked)] = (), design: Annotated[UploadFile | None, File()] = None):
    """`review`: the person can look at a large design first. `picked`: what the person chose there. `design`: the file of the Figma plugin, instead of a link."""
    file = design.file if design and design.filename else None
    then = "pipeline"

    def from_figma() -> tuple[figma.FigmaClient | exported.Exported, str, list[dict]]:
        if file:
            made = exported.read(file)
            return made, made.key, start.exact(made.frames)
        value = new_token.strip()
        if not value and not token.get(store):
            raise figma.FigmaError("Chưa có token.", "Dán token Figma vào ô bên trên.")
        key, nodes, several = figma.parse_links(link)
        client, node = request.app.state.figma(value or None), nodes[0] if nodes else None
        if picked:
            return client, key, picked
        if several:
            frames = client.exactly(key, nodes)
            if value:
                token.save(store, value)
            return client, key, start.exact(frames)
        listed = client.frames(key, node)
        if value:
            token.save(store, value)  # only a token that works
        start.arrange(listed)
        linked = [f for f in listed if node in (f["node_id"], f["page"])] or ([] if node else listed)
        if review and start.designs(linked and [*linked, *(f for f in listed if f.get("parent") in {x["node_id"] for x in linked})]):
            raise Review
        frames, _ = start.choose(listed, node, [], False)
        return client, key, frames

    try:
        project, then = make_project(s, store, name, title, repo_dir, bool(file or link.strip()), progress_key, from_figma, then)
    except Review:
        url = f"/projects/new/choose?{urlencode({'link': link.strip(), 'repo_dir': repo_dir.strip(), 'title': title.strip()})}"
        return {"url": url} if wants_json(request) else go(url)
    s.commit()
    url = f"/projects/{project.id}/{then}"
    return {**project_info(project), "url": url} if wants_json(request) else go(url)


class Review(Exception):
    """A person should choose from the design first."""


def make_project(s, store: Store, name: str, title: str, repo_dir: str, has_design: bool, progress_key: str, from_figma, then: str) -> tuple[Project, str]:
    if repo_dir.strip():
        folder = Path(repo_dir.strip()).expanduser()
        if (folder / "ui-match" / "screens.yaml").is_file() and not has_design:
            project = workflow.open_repo(store, s, folder)
        else:  # a new app: everything starts from the design
            if not folder.is_dir():
                raise UserError(f"Không có thư mục {folder}.")
            if not has_design:
                raise UserError("Kho mã này chưa dùng UI Match. Dán liên kết Figma hoặc chọn tệp từ tiện ích để tạo ca kiểm thử.")
            with progress.track(progress_key):
                client, key, frames = from_figma()
                project = start.from_frames(store, s, folder, client, key, frames)["project"]
            then = "cases"
        if title.strip():
            project.title = title.strip()[:100]
    else:
        wanted = name.strip() or start.slug(title), title.strip()[:100]
        if has_design:
            with progress.track(progress_key):
                client, key, frames = from_figma()
                chosen: dict[str, str] = {}
                for f in frames:
                    chosen[f.get("screen_id") or start.screen_id(f["name"], set(chosen))] = f["node_id"]
                project = create_project(s, *wanted)
                s.commit()  # Figma is slow, and an open change would lock the database for that long
                try:
                    workflow.sync(store, s, project, client, chosen, key)
                except Exception:
                    s.rollback()
                    s.delete(project)
                    s.commit()
                    raise
            then = "cases"
        else:
            project, then = create_project(s, *wanted), "designs"
    return project, then


@router.post("/sample")
def sample(request: Request, s: S, store: St):
    project, run = load_sample(store, s)
    if run:
        request.app.state.jobs.start(run.id, None)
        return go(f"/runs/{run.id}")
    return go(f"/projects/{project.id}/reports")


NEXT_TEXT = {"edit_cases": "Trợ lý sửa ca kiểm thử theo góp ý", "implement": "Đưa cho trợ lý lập trình viết giao diện", "run": "Chạy kiểm thử", "done": "Xong"}


@router.get("/projects/{project_id}/pipeline")
def pipeline_page(request: Request, project_id: int, s: S, store: St):
    project = find(s, Project, project_id)
    config = workflow.config_of(project)
    rows = []
    steps = statuses(store, s, project)
    states = {r["screen_id"]: r for r in steps}
    for screen in screens_of(s, project.id):
        last = pipeline.latest_result(s, screen)
        run = None
        if last:
            r, rs = last
            run = {"id": r.id, "screen_run_id": rs.id, "result": rs.status,
                   "score": views.score(rs.kind, rs.passed, rs.total, not_checked_count(rs)) if rs.kind else {}}
        design = latest_design(s, screen.id)
        look = {"image_url": f"/designs/{design.id}/image", "shape": views.shape(*workflow.image_size(store.design_file(design.id)))} if design else {}
        state = states.get(screen.name)
        if not state:  # not declared in screens.yaml: compared by hand, outside the flow
            rows.append({**look, "screen_id": screen.name, "state": "VERIFIED" if screen.verified else "Ngoài luồng", "step": 6 if run else 1, "run": run, "outside": True,
                         "next_text": "Xong" if screen.verified else "So thủ công, không nằm trong screens.yaml" if config else "So thủ công"})
            continue
        step = {"edit_cases": 2, "review_cases": 3, "confirm_mapping": 3, "implement": 4, "run": 5, "review": 7, "done": 7}[state["next_step"]]
        if state.get("problem"):
            step = 1
        waiting = state["next_step"] if state["next_step"] in pipeline.FOR_A_PERSON else None
        action = None
        if state.get("problem"):
            waiting, action = "confirm_mapping", {"label": "Đọc Figma", "href": f"/projects/{project.id}/designs"}
        elif waiting == "review_cases":
            action = {"label": "Duyệt ca kiểm thử", "href": f"/projects/{project.id}/cases?screen={screen.name}"}
        elif waiting == "confirm_mapping":
            action = {"label": "Xác nhận phần ghép", "href": f"/projects/{project.id}/mapping?screen={screen.name}"}
        elif waiting == "review" and run:
            action = {"label": "Duyệt kết quả", "href": f"/runs/{run['id']}/screens/{run['screen_run_id']}"}
        by = screen.verified.get("by")
        rows.append({**look, "screen_id": screen.name, "state": state["state"], "missing": state["missing_tags"], "step": step, "waiting": waiting,
                     "action": action, "run": run, "rounds": pipeline.fix_rounds(s, screen),
                     "skipped_implement": state["state"] == "IMPLEMENTED",
                     "next_text": f"Xong, {by} đã duyệt" if state["next_step"] == "done" and by else NEXT_TEXT.get(state["next_step"], "")})
    rows.sort(key=lambda r: not r.get("waiting"))
    return page(request, "pipeline.html", steps=steps, project=project, page="pipeline", rows=rows,
                config_changed=approvals.unapproved(project, screens_of(s, project.id)))


@router.post("/projects/{project_id}/approve-config")
def approve_config(project_id: int, s: S, by: Annotated[str, Form()]):
    project = find(s, Project, project_id)
    if not by.strip():
        raise UserError("Nhập tên người xác nhận.")
    approvals.approve_settings(project, by.strip())
    for x in screens_of(s, project.id):
        if x.mapping or x.masks:
            approvals.approve_screen(project, x, by.strip())
    s.add(project)
    workflow.save_approvals(s, project)
    s.commit()
    return go(f"/projects/{project.id}/pipeline")


@router.get("/projects/{project_id}/reports")
def reports(request: Request, project_id: int, s: S):
    project = find(s, Project, project_id)
    runs = s.exec(select(Run).where(Run.project_id == project.id).order_by(Run.id.desc()).limit(100))
    return page(request, "reports.html", project=project, page="reports", runs=[run_row(s, r) for r in runs])


THRESHOLD_TEXT = {
    "position_dp": ("Vị trí x, y lệch tối đa", "dp"), "size_dp": ("Rộng, cao lệch tối đa", "dp"),
    "text_size_dp": ("Rộng, cao của chữ lệch tối đa", "dp"), "delta_e": ("Màu lệch tối đa", "Delta E"),
    "font_size_sp": ("Cỡ chữ lệch tối đa", "sp"), "radius_dp": ("Bo góc lệch tối đa", "dp, 0 là không kiểm tra"),
    "medium_dp": ("Mức Vừa khi lệch hơn", "dp"), "high_dp": ("Mức Cao khi lệch hơn", "dp"),
    "pass_percent": ("Màn hình đạt khi điểm từ", "%"),
    "alike_percent": ("Phần tử đạt khi ảnh giống từ", "%, 0 là không kiểm tra"), "cell_ssim": ("Chỉ có ảnh: SSIM tối thiểu của một ô", "0 đến 1"),
    "cell_delta_e": ("Chỉ có ảnh: màu lệch tối đa của một ô", "Delta E"),
}


@router.get("/projects/{project_id}/settings")
def settings(request: Request, project_id: int, s: S, saved: int = 0):
    project = find(s, Project, project_id)
    rejected: dict[str, int] = {}
    for f in s.exec(select(Finding).join(RunScreen, RunScreen.id == Finding.run_screen_id)
                    .where(Finding.project_id == project.id, Finding.status == "false_positive")):
        rejected[CHECK_TEXT[f.check]] = rejected.get(CHECK_TEXT[f.check], 0) + 1
    return page(request, "settings.html", project=project, page="settings", p=project, holds=contents(s, project),
                thresholds=[(k, *THRESHOLD_TEXT[k], limits(project.thresholds)[k]) for k in DEFAULT_THRESHOLDS],
                rejected=sorted(rejected.items(), key=lambda x: -x[1]),
                **({"flash": {"kind": "good", "text": "Đã lưu."}} if saved else {}))


@router.post("/projects/{project_id}/settings")
def save_settings(project_id: int, s: S, form: Sent):
    project = find(s, Project, project_id)

    def number(key: str, low: float, high: float) -> float:
        try:
            value = float(str(form.get(key, "")).replace(",", ".") or 0)
        except ValueError:
            value = float("nan")
        if not low <= value <= high:
            raise UserError(f"Giá trị của “{THRESHOLD_TEXT.get(key, (key,))[0]}” phải từ {low:g} đến {high:g}.")
        return value

    allowed = {"pass_percent": (0, 100), "alike_percent": (0, 100), "cell_ssim": (0, 1)}
    project.thresholds = {k: number(k, *allowed.get(k, (0, 1000))) for k in DEFAULT_THRESHOLDS}
    project.insets = {k: v for k in ("top", "bottom", "left", "right") if (v := number(f"inset_{k}", -1000, 1000))}
    project.frame_unit = "px" if form.get("frame_unit") == "px" else "dp"
    project.density_dpi = int(number("density_dpi", 0, 1000)) or None
    if project.frame_unit == "px" and not project.density_dpi:
        raise UserError("Khung vẽ theo px thì cần mật độ điểm ảnh của thiết bị.")
    s.add(project)
    workflow.save_approvals(s, project)
    s.commit()
    return go(f"/projects/{project.id}/settings?saved=1")


@router.post("/projects/{project_id}/delete")
def delete_project(project_id: int, s: S, store: St, confirm: Annotated[str, Form()] = ""):
    project = find(s, Project, project_id)
    if confirm != project.name:
        raise UserError("Chưa xác nhận xóa dự án.")
    runner.delete_project(store, s, project)
    return go("/projects?deleted=1")


@router.post("/projects/{project_id}/reload-repo")
def reload_repo(project_id: int, s: S, store: St):
    project = find(s, Project, project_id)
    workflow.open_repo(store, s, Path(project.repo_dir))
    workflow.import_repo(store, s, project)
    s.commit()
    return go(f"/projects/{project.id}/settings?saved=1")
