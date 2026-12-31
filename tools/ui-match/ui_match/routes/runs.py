from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel
from sqlmodel import select
from starlette.concurrency import run_in_threadpool

from .. import views
from ..i18n import environment, language, t
from ..models import Chat, Design, Finding, Project, Run, RunEvent, RunScreen, Screen, Setting, now
from ..llm import settings as llm_settings
from ..services import evidence, report, robolectric, runner, workflow
from ..services.compare_spec import percent
from ..store import UserError, iso, latest_capture, screens_of
from .common import S, Sent, St, devices, find, go, page, picture, wants_json

router = APIRouter()


def image_url(rs: RunScreen, what: str) -> str:
    return f"/run-screens/{rs.id}/{what}.png"


def live_serial(run: Run) -> str | None:
    """The device to show while the run works. Robolectric draws nothing that can be watched."""
    return None if run.serial == robolectric.SERIAL else run.serial


@router.get("/projects/{project_id}/run")
def run_page(request: Request, project_id: int, s: S, where: str = "here"):
    project = find(s, Project, project_id)
    found, problem = devices(request)
    return page(request, "run_new.html", project=project, page="run", devices=found, device_error=problem, on_device=where == "device" and bool(found),
                chosen=project.device if any(d["serial"] == project.device for d in found) else found[0]["serial"] if found else None,
                screens=[(x.name, bool(latest_capture(s, x.id))) for x in screens_of(s, project.id)])


@router.post("/projects/{project_id}/runs")
def start(request: Request, project_id: int, s: S, store: St, form: Sent):
    project = find(s, Project, project_id)
    names = form.getlist("screen")
    screens = [x for x in screens_of(s, project.id) if not names or x.name in names]
    source = "compose" if form.get("source") == "compose" else "existing"
    kind = "verify" if form.get("kind") == "verify" else "compare"
    if kind == "verify" and not project.repo_dir:
        raise UserError("Nghiệm thu cần dự án gắn với kho mã.")
    config = workflow.config_of(project)
    if source == "compose" or kind == "verify":
        source = "compose"
        screens = [x for x in screens if config and config.screen(x.name)]
    elif missing := [x.name for x in screens if not latest_capture(s, x.id)]:
        raise UserError(f"Chưa có ảnh từ thiết bị cho: {', '.join(missing)}. Vào trang Thiết bị, chụp các màn hình này rồi chạy lại.")
    serials = [str(x) for x in form.getlist("serial")] if source == "compose" else [None]
    if form.get("where") == "here" and source == "compose" and kind != "verify":
        serials = [robolectric.SERIAL]
    if not serials:
        raise UserError("Chưa chọn thiết bị để chạy kiểm thử Compose.")
    runs = runner.create_batch(s, project, screens, list(dict.fromkeys(serials)), kind=kind, source=source, build=bool(form.get("build")))
    s.commit()
    for run in runs:
        request.app.state.jobs.start(run.id, run.serial)
    if wants_json(request):
        return {"run_ids": [r.id for r in runs]}
    return go(f"/runs/{runs[0].id}" if len(runs) == 1 else f"/batches/{runs[0].id}")


@router.get("/batches/{batch}")
def batch_page(request: Request, batch: int, s: S):
    """The same screens on several devices, side by side."""
    runs = s.exec(select(Run).where(Run.batch == batch).order_by(Run.id)).all()
    if not runs:
        raise HTTPException(404, t("Không tìm thấy."))
    table: dict[str, list] = {}
    for i, run in enumerate(runs):
        for r in report.run_screens(s, run.id):
            cells = table.setdefault(r.name, [None] * len(runs))
            cells[i] = {"result": r.status, "error": r.error, "href": f"/runs/{run.id}/screens/{r.id}" if r.status in ("PASS", "FAIL") else f"/runs/{run.id}",
                        "score": views.score(r.kind, r.passed, r.total, report.not_checked_count(r)) if r.kind else None}
    states = [r.status for r in runs]
    return page(request, "batch.html", project=find(s, Project, runs[0].project_id), page="reports", batch=batch, table=table.items(),
                result=runner.worst(states), active=not all(r.finished for r in runs),
                runs=[{"id": r.id, "status": r.status, "device": r.device or r.serial, "serial": live_serial(r), "active": not r.finished, "build": r.device_build,
                       "violations": r.violations} for r in runs])


def rows_of(s, run: Run) -> list[dict]:
    return [{"screen_id": r.name, "result": r.status, "error": r.error,
             "score": views.score(r.kind, r.passed, r.total, report.not_checked_count(r)) if r.kind else None} for r in report.run_screens(s, run.id)]


def result_page(run: Run, screen_ids: list[int]) -> str | None:
    """Where a run with Robolectric leads by itself: to the overlay. After an error the log says more."""
    if run.serial != robolectric.SERIAL or run.status not in ("PASS", "FAIL"):
        return None
    return f"/runs/{run.id}/screens/{screen_ids[0]}" if len(screen_ids) == 1 and not run.violations else f"/runs/{run.id}/report"


def done_count(rows: list[dict]) -> int:
    return sum(r["result"] not in ("QUEUED", "RUNNING") for r in rows)


def progress_of(run: Run, rows: list[dict], known_tests: int) -> dict:
    """The bar and the words above it. A verify is not done with its screens: the existing tests of the app come next."""
    done, total, tests, all_tests = done_count(rows), len(rows), run.tests_done or 0, run.tests_total or known_tests
    if run.finished or run.kind != "verify":
        return {"percent": round(100 * done / (total or 1)), "text": t(f"Xong {done}/{total} màn hình"), "now": ""}
    percent = min(99, round(100 * (done + tests) / (total + (all_tests or 1))))
    if run.tests_done is None:
        return {"percent": percent, "text": t(f"Bước 1/2: đã so {done}/{total} màn hình"), "now": ""}
    return {"percent": percent, "now": run.test_now or "",
            "text": t(f"Bước 2/2: đang chạy kiểm thử có sẵn của ứng dụng, xong {tests}/{all_tests}") if all_tests else t("Bước 2/2: đang chạy kiểm thử có sẵn của ứng dụng")}


def line(e: RunEvent) -> dict:
    return {"time": report.when(e.at)[-5:], "level": e.level, "message": t(e.message)}


@router.get("/runs/{run_id}")
def run_progress(request: Request, run_id: int, s: S):
    run = find(s, Run, run_id)
    rows = rows_of(s, run)
    log = [line(e) for e in s.exec(select(RunEvent).where(RunEvent.run_id == run.id).order_by(RunEvent.id))]
    return page(request, "run.html", project=find(s, Project, run.project_id), page="run", screens=rows, log=log,
                run={"id": run.id, "status": run.status, "device": run.device or run.serial, "serial": live_serial(run), "active": run.status in ("QUEUED", "RUNNING"),
                     "source_text": ("Nghiệm thu: " if run.kind == "verify" else "") + report.SOURCE_TEXT[run.source], "progress": progress_of(run, rows, len(find(s, Project, run.project_id).known_tests))})


@router.get("/runs/{run_id}/events")
async def events(request: Request, run_id: int, store: St, skip: int = 0):
    def read(after: int) -> tuple[list[RunEvent], Run | None, list[dict], int, list[int]]:
        with store.session() as s:
            run = s.get(Run, run_id)
            found = s.exec(select(RunEvent).where(RunEvent.run_id == run_id, RunEvent.id > after).order_by(RunEvent.id)).all()
            ids = [r.id for r in report.run_screens(s, run_id)]
            return found, run, rows_of(s, run) if run else [], len(s.get(Project, run.project_id).known_tests) if run else 0, ids

    async def stream():
        after, left, shown = 0, skip, None
        while not await request.is_disconnected():
            # The CLI may be the one running, so progress is read from the shared database.
            found, run, rows, known_tests, ids = await run_in_threadpool(read, after)
            if run is None:
                break
            for e in found:
                after = e.id
                if left > 0:
                    left -= 1
                    continue
                yield f"event: log\ndata: {json.dumps(line(e))}\n\n"
            state = progress_of(run, rows, known_tests)
            if (rows, state) != shown:
                shown = rows, state
                html = environment(language()).get_template("_run_rows.html").render(screens=rows)
                yield f"event: progress\ndata: {json.dumps({**state, 'rows': html})}\n\n"
            if run.finished:
                yield f"event: end\ndata: {json.dumps({'next': result_page(run, ids)})}\n\n"
                break
            await asyncio.sleep(0.5)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


@router.post("/runs/{run_id}/cancel")
def cancel(run_id: int, s: S):
    run = find(s, Run, run_id)
    run.cancel = True
    s.add(run)
    s.commit()
    return {"run_id": run.id}


@router.get("/runs/{run_id}/report")
def run_report(request: Request, run_id: int, s: S, store: St):
    run = find(s, Run, run_id)
    if not run.finished:
        return go(f"/runs/{run.id}")
    return page(request, "report.html", project=find(s, Project, run.project_id), page="reports", can_build=llm_settings.shown(store)["ready"], **report.run_view(store, s, run, image_url))


@router.post("/runs/{run_id}/build")
def build_missing(request: Request, run_id: int, s: S):
    """The agent writes what the report says is missing, in the last chat of this app."""
    run = find(s, Run, run_id)
    project, todo = find(s, Project, run.project_id), report.still(run)
    if not todo or not project.repo_dir:
        raise UserError("Báo cáo này không còn phần nào thiếu.")
    chat = s.exec(select(Chat).where(Chat.repo_dir == project.repo_dir).order_by(Chat.updated.desc())).first()
    if chat and chat.state in ("working", "waiting"):
        raise UserError("Trợ lý đang làm trong ứng dụng này. Mở khung trò chuyện để xem, rồi bấm lại khi trợ lý xong.")
    if not chat:
        last = s.get(Setting, "chat_auto")
        chat = Chat(repo_dir=project.repo_dir, auto=bool(last and last.value))
        s.add(chat)
        s.commit()
    request.app.state.chats.send(chat.id, evidence.request(run.id, todo))
    return go(f"/chats/{chat.id}")


@router.get("/runs/{run_id}/screens/{rs_id}")
def screen_report(request: Request, run_id: int, rs_id: int, s: S, store: St):
    run, rs = find(s, Run, run_id), find(s, RunScreen, rs_id)
    if rs.run_id != run.id:
        raise HTTPException(404, t("Không tìm thấy."))
    view = report.screen_view(store, s, run, rs, image_url)
    return page(request, "screen_report.html", project=find(s, Project, run.project_id), page="reports", run=run, s=view,
                findings=view["findings"], not_checked=view["not_checked"])


@router.get("/run-screens/{rs_id}/{what}.png")
def run_image(request: Request, rs_id: int, what: str, s: S, store: St):
    rs = find(s, RunScreen, rs_id)
    path = store.run_file(rs.run_id, rs.id, what) if what in ("design", "device", "diff") else None
    if not path or not path.is_file():
        raise HTTPException(404, t("Không có ảnh."))
    return picture(request, path)


@router.get("/runs/{run_id}/export")
def export(run_id: int, s: S, store: St, format: str = "html"):
    run = find(s, Run, run_id)
    name = f"ui-match-run-{run.id}"
    if format == "json":
        return JSONResponse(report.run_json(s, run), headers={"Content-Disposition": f'attachment; filename="{name}.json"'})
    return HTMLResponse(report.standalone_html(store, s, run), headers={"Content-Disposition": f'attachment; filename="{name}.html"'})


class ReviewIn(BaseModel):
    status: str
    by: str
    reason: str = ""


@router.patch("/findings/{finding_id}")
def review(finding_id: int, body: ReviewIn, s: S):
    f = find(s, Finding, finding_id)
    runner.review(s, f, body.status, body.by, body.reason)
    s.commit()
    rs = find(s, RunScreen, f.run_screen_id)
    return {"status": f.status, "screen_result": rs.status}


class ReviewManyIn(ReviewIn):
    ids: list[int]


@router.patch("/findings")
def review_many(body: ReviewManyIn, s: S):
    """The same decision for every ticked finding: all of them or none."""
    for finding_id in dict.fromkeys(body.ids):
        runner.review(s, find(s, Finding, finding_id), body.status, body.by, body.reason)
    s.commit()
    return {"reviewed": len(set(body.ids))}


@router.post("/runs/{run_id}/verify")
def verify_all(run_id: int, s: S, store: St, form: Sent):
    """Every screen of the run that can be verified."""
    run = find(s, Run, run_id)
    for rs in report.run_screens(s, run.id):
        if report.screen_view(store, s, run, rs, image_url)["can_verify"]:
            _verify(s, store, rs.id, form)
    s.commit()
    return go(f"/runs/{run.id}/report")


@router.post("/screen-runs/{rs_id}/verify")
def verify_screen(rs_id: int, s: S, store: St, form: Sent):
    """The last step belongs to a person: the CLI has no command for it."""
    rs = _verify(s, store, rs_id, form)
    s.commit()
    return go(f"/runs/{rs.run_id}/screens/{rs.id}")


def _verify(s, store, rs_id: int, form) -> RunScreen:
    by = str(form.get("by") or "").strip()
    rs = find(s, RunScreen, rs_id)
    run, project, screen = find(s, Run, rs.run_id), find(s, Project, find(s, Run, rs.run_id).project_id), find(s, Screen, rs.screen_id)
    view = report.screen_view(store, s, run, rs, image_url)
    if not by:
        raise UserError("Nhập tên người duyệt.")
    if not view["can_verify"]:
        raise UserError(view["verify_hint"] or "Màn hình này đã được nghiệm thu.")
    design = find(s, Design, rs.design_id)
    screen.verified = {"spec_hash": design.spec_hash, "by": by, "at": iso(now()), "build": run.device_build, "version": design.version, "run_id": run.id}
    s.add(screen)
    workflow.save_approvals(s, project)
    return rs
