"""Report data for the web pages, the self-contained HTML file and the JSON for the skill."""
from __future__ import annotations

import base64
import os
import re
from datetime import datetime
from pathlib import Path

from sqlmodel import Session, select

from .. import views
from ..i18n import environment, language, script
from ..models import Capture, Design, Finding, Project, Run, RunScreen, Screen
from ..store import Store
from . import causes, handoff, robolectric, runner
from .compare_spec import CHECK_TEXT

HERE = Path(__file__).resolve().parent.parent
BASE_URL = os.environ.get("UI_MATCH_URL", "http://127.0.0.1:8000")
SOURCE_TEXT = {"compose": "Lấy giao diện từ kiểm thử Compose", "existing": "Dùng ảnh đã chụp"}


def when(at: datetime | None) -> str:
    """Stored in UTC, shown in the time zone of this PC."""
    if at is None:
        return ""
    from datetime import timezone
    return at.replace(tzinfo=timezone.utc).astimezone().strftime("%d/%m/%Y %H:%M")


def not_checked_count(rs: RunScreen) -> int:
    """`all` stands for one element that has no counterpart; masked cells carry their number."""
    return sum(u.get("cells", 1) for u in rs.not_checked)


def sorted_findings(s: Session, rs: RunScreen) -> list[Finding]:
    def size(f: Finding) -> float:
        if f.check == "region":
            return f.weight
        return abs(f.actual - f.expected) if isinstance(f.actual, (int, float)) and isinstance(f.expected, (int, float)) else 0
    return sorted(runner.findings_of(s, rs.id), key=lambda f: (f.status in runner.SETTLED, views.SEVERITY_ORDER[f.severity], -size(f)))


def finding_views(findings: list[Finding], rs: RunScreen, like: dict | None) -> list[dict]:
    seen, result = set(), []
    for n, f in enumerate(findings, 1):
        v = views.finding({**f.model_dump(), "reviewed_at": when(f.reviewed_at)}, n, rs.width, rs.height)
        v["same_place"] = f.element_id in seen
        seen.add(f.element_id)
        alike = f.actual if f.check in ("region", "image") else (like or {}).get("elements", {}).get(f.element_id)
        if alike is not None:
            v["alike"] = views.number(alike)
        result.append(v)
    return result


def cause_views(findings: list[Finding], shown: list[dict]) -> list[dict]:
    """What is still open, one line for each likely cause. The most serious first."""
    view = {id(f): v for f, v in zip(findings, shown)}
    found = [views.cause(c.kind, [view[id(f)] for f in c.findings], c.elements, c.offsets)
             for c in causes.group([f for f in findings if f.status not in runner.SETTLED])]
    return sorted(found, key=lambda c: views.SEVERITY_ORDER[c["severity"]])


def good_views(rs: RunScreen, like: dict | None, findings: list[Finding]) -> list[dict]:
    """The numbers go on after those of the findings. Left out: what holds something that is wrong, because green
    around it would say that all of it is fine, and what is as large as the picture."""
    wrong = [b for f in findings if f.status not in runner.SETTLED and (b := f.design_bounds)]

    def holds(a: dict, b: dict) -> bool:
        return a["x"] - 1 <= b["x"] and a["y"] - 1 <= b["y"] and b["x"] + b["w"] <= a["x"] + a["w"] + 1 and b["y"] + b["h"] <= a["y"] + a["h"] + 1

    good = [views.good(g, rs.width, rs.height) for g in (like or {}).get("good", [])
            if not any(holds(g["design_bounds"], b) for b in wrong)]
    good = [g for g in good if g["design_box"] and g["device_box"] and g["design_box"]["w"] * g["design_box"]["h"] < 9000 or rs.width < 600]
    for n, g in enumerate(good, len(findings) + 1):
        alike = like["elements"].get(g["element_id"])
        g.update(number=n, id=f"ok-{rs.id}-{n}", alike=None if alike is None else views.number(alike))
    return good


def last_results(store: Store, s: Session, project: Project, screen: Screen) -> tuple[RunScreen, dict[str, str]] | None:
    """The newest comparison of a screen, and PASS or FAIL for its elements. What holds something wrong is a FAIL too."""
    rs = s.exec(select(RunScreen).where(RunScreen.screen_id == screen.id, RunScreen.status.in_(("PASS", "FAIL"))).order_by(RunScreen.id.desc())).first()
    if not rs:
        return None
    findings, like = sorted_findings(s, rs), runner.look(store, s, project, rs)
    results = {g["element_id"]: "FAIL" for g in like["good"]} | {g["element_id"]: "PASS" for g in good_views(rs, like, findings)}
    for f in findings:
        if f.status in runner.SETTLED:
            results.setdefault(f.element_id, "PASS")
        else:
            results[f.element_id] = "FAIL"
    return rs, results


def screen_view(store: Store, s: Session, run: Run, rs: RunScreen, image_url) -> dict:
    findings = sorted_findings(s, rs)
    design = s.get(Design, rs.design_id) if rs.design_id else None
    capture = s.get(Capture, rs.capture_id) if rs.capture_id else None
    screen = s.get(Screen, rs.screen_id)
    project = s.get(Project, run.project_id)
    has_images = rs.status in ("PASS", "FAIL")
    like = runner.look(store, s, project, rs) if has_images else None
    open_findings = [f for f in findings if f.status not in runner.SETTLED]
    shown = finding_views(findings, rs, like)
    needs_verify_run = bool(project.repo_dir) and run.kind != "verify"
    verified = screen.verified if screen.verified.get("run_id") == run.id else None
    hint = None
    if rs.status == "FAIL":
        hint = "Chưa nghiệm thu được: còn lỗi mức Cao chưa duyệt hoặc điểm dưới ngưỡng."
    elif needs_verify_run:
        hint = "Muốn nghiệm thu thì chạy ui-match verify trước."
    elif run.status != "PASS":
        hint = "Chưa nghiệm thu được vì lần chạy này chưa đạt."
    elif design and not design.has_spec:
        hint = "Chỉ nghiệm thu được màn hình có thông số Figma."
    return {
        "id": rs.id, "screen_id": rs.name, "result": rs.status, "error": rs.error, "pass_percent": views.number(rs.pass_percent),
        "score": views.score(rs.kind, rs.passed, rs.total, not_checked_count(rs)) if rs.kind else None,
        "reviewed_score": views.score(rs.kind, runner.adjusted(rs, findings), rs.total, 0) if rs.kind else None,
        **{f"{k}_url": image_url(rs, k) if has_images else None for k in ("design", "device", "diff")},
        "design_label": f"Phiên bản {design.version}" if design else "",
        "device_label": ", ".join(filter(None, (capture.device, when(capture.created)))) if capture else "",
        **{k: sum(f.severity == k for f in open_findings) for k in ("high", "medium", "low")},
        "new": sum(f.is_new and f.status not in runner.SETTLED for f in findings),
        "findings": shown, "causes": cause_views(findings, shown), "good": good_views(rs, like, findings),
        "look": like, "alike": like and views.number(like["same"]),
        "not_checked": [{**u, "check_text": CHECK_TEXT[u["check"]]} for u in rs.not_checked],
        "verified": verified, "verified_at": when(datetime.strptime(verified["at"], "%Y-%m-%dT%H:%M:%SZ")) if verified else "", "verify_hint": hint, "can_verify": hint is None and not verified,
        "mode": "overlay" if run.serial == robolectric.SERIAL else "side",
        "href": f"/runs/{run.id}/screens/{rs.id}", "shape": views.shape(rs.width or 1, rs.height or 1), "width": rs.width,
    }


def still(run: Run) -> dict | None:
    """Tests and cases that the agent can write."""
    todo = (run.evidence or {}).get("missing")
    return todo if todo and (todo["tests"] or todo["cases"]) else None


def proof(run: Run, screens: list[dict], capture: Capture | None) -> dict | None:
    """What this run proves, and what it does not. Each line: (ok, warn or bad; text)."""
    e = run.evidence
    if not e or not e.get("screens"):
        return None  # a run without a repository, or of an older version
    for x in screens:
        if not (own := e["screens"].get(x["screen_id"])) or not x["score"]:
            continue
        lines, seen, score = [], own["approved"], x["score"]
        if x["screen_id"] in e.get("missing", {}).get("ui", []):
            lines.append(("bad", "Màn hình này chưa được viết giao diện, nên các khác biệt ở dưới là bình thường."))
        settled = x["reviewed_score"]["passed"] - score["passed"]
        lines.append(("ok" if x["result"] == "PASS" else "bad", f"Khớp {score['passed']}/{score['total']} giá trị với Figma: vị trí, cỡ, màu, chữ, ảnh. Điểm {score['percent']}%, cần {x['pass_percent']}%."))
        if x["high"] + x["medium"] + x["low"]:
            lines.append(("bad" if x["high"] else "warn", f"Còn {x['high']} khác biệt mức Cao, {x['medium']} mức Vừa, {x['low']} mức Thấp."))
        if settled:
            lines.append(("warn", f"{settled} khác biệt đã được người dùng chấp nhận."))
        ran = [c for c in own["cases"] if c["result"]]
        good = sum(c["result"] == "PASS" for c in ran)
        if own["cases"]:
            lines.append(("ok" if good == len(own["cases"]) else "bad" if good < len(ran) else "warn", f"{good}/{len(own['cases'])} ca kiểm thử hành vi đạt."))
        guessed = sum(c["source"] == "assumed" for c in own["cases"])
        if guessed:
            lines.append(("warn", f"{guessed} ca kiểm thử hành vi do trợ lý tự đoán, Figma không nói rõ."))
        if score["not_checked"]:
            lines.append(("warn", f"{score['not_checked']} giá trị không kiểm tra được, xem lý do trong phần chi tiết."))
        lines.append(("ok", f"Ca kiểm thử do {seen['by']} duyệt.") if seen and not seen.get("auto") else ("warn", "Ca kiểm thử do trợ lý tự duyệt, hãy nhìn ảnh Figma xem có đúng màn hình cần làm.") if seen else ("warn", "Chưa ai duyệt ca kiểm thử của màn hình này."))
        x["proof"] = {"new": x["screen_id"] in e.get("missing", {}).get("ui", []), "alerts": (seen or {}).get("warnings") or [], "passed": good, "auto": bool(seen and seen.get("auto")), "figma": own["figma"], "taken": when(datetime.strptime(own["taken"], "%Y-%m-%dT%H:%M:%SZ")) if own["taken"] else "", "lines": lines, "cases": own["cases"]}
    good, compared = sum(x["result"] == "PASS" for x in screens), [x for x in screens if x["score"]]
    lines = [("ok" if e["link"] else "warn", "Ảnh mẫu và số đo lấy thẳng từ Figma, không ai nhập tay." if e["link"] else "Không có liên kết Figma của bản thiết kế này trong kho mã."),
             ("ok", "Ảnh ứng dụng là giao diện Compose thật của mã trong kho mã, do kiểm thử chụp trong lần chạy này.")]
    lines.append(("ok", "Biên dịch sạch. Tệp kiểm thử, số đo, ngưỡng và vùng che đúng như UI Match tạo và người dùng xác nhận.") if e["final"] and not run.violations else
                 ("bad", "Kiểm tra lần cuối có vấn đề, xem mục Việc cần làm.") if e["final"] else ("warn", "Đây là lần chạy thường. Chưa kiểm tra xem có ai sửa tệp kiểm thử hay ngưỡng, nên chưa nghiệm thu được."))
    if e["here"]:
        lines.append(("warn", "Vẽ trên máy tính bằng Robolectric. Phông chữ và cài đặt riêng của thiết bị thật chưa được kiểm tra."))
    return {"good": good, "all": len(screens), "auto": any(x.get("proof") and x["proof"]["auto"] for x in screens), "link": e["link"], "lines": lines, "passed": sum(x["score"]["passed"] for x in compared), "total": sum(x["score"]["total"] for x in compared)}


def run_screens(s: Session, run_id: int) -> list[RunScreen]:
    return list(s.exec(select(RunScreen).where(RunScreen.run_id == run_id).order_by(RunScreen.id)))


def run_view(store: Store, s: Session, run: Run, image_url) -> dict:
    rows = run_screens(s, run.id)
    screens = [screen_view(store, s, run, rs, image_url) for rs in rows]
    order = {"FAIL": 0, "ERROR": 1, "CANCELLED": 2, "PASS": 3}
    previous, changes = None, {"new": [], "remaining": [], "fixed": []}
    for rs in rows:
        if rs.status not in ("PASS", "FAIL"):
            continue
        old = runner.previous_screen(s, run, rs)
        if not old:
            continue
        previous = max(previous or 0, old.run_id)
        current = [f for f in runner.findings_of(s, rs.id)]
        for f in current:
            if f.status not in runner.SETTLED:
                changes["new" if f.is_new else "remaining"].append(f)
        changes["fixed"] += [f for f in runner.findings_of(s, old.id)
                             if f.status not in runner.SETTLED and not any(runner.same_finding(f, g) for g in current)]
    capture = max((c for rs in rows if rs.capture_id and (c := s.get(Capture, rs.capture_id))), key=lambda c: c.width_px * c.height_px, default=None)
    versions = sorted({s.get(Design, rs.design_id).version for rs in rows if rs.design_id})
    seconds = round((run.finished - run.created).total_seconds()) if run.finished else None
    facts = [("Ứng dụng", capture and capture.app), ("Thiết bị", run.device or (capture and capture.device)),
             ("Bản dựng", run.device_build or (capture and capture.build)),
             ("Màn hình", capture and f"{capture.width_px} × {capture.height_px} px, {capture.density_dpi} dpi"),
             ("Phiên bản thiết kế", ", ".join(map(str, versions))), ("Bắt đầu", when(run.created)),
             ("Thời gian chạy", None if seconds is None else f"{seconds} giây" if seconds < 120 else f"{round(seconds / 60)} phút")]
    return {
        "run": {"id": run.id, "status": run.status, "kind": run.kind}, "proof": proof(run, screens, capture), "missing": still(run), "handoff": (found := handoff.of_run(s, run, rows)), "handoff_text": handoff.text(found),
        "screens": sorted(screens, key=lambda x: order.get(x["result"], 2)),
        "counts": {k: sum(rs.status == k for rs in rows) for k in ("PASS", "FAIL", "ERROR")},
        "previous": previous, "integrity": run.violations,
        "changes": {k: [{"screen_id": f.screen, "element_id": f.element_id, "check_text": CHECK_TEXT[f.check]} for f in v]
                    for k, v in changes.items()},
        "facts": [(k, v) for k, v in facts if v],
    }


def run_json(s: Session, run: Run, base_url: str = BASE_URL) -> dict:
    """Plan section 9: read by the skill."""
    keys = ("element_id", "check", "severity", "expected", "actual", "unit", "status")

    def causes_of(findings: list[Finding]) -> list[dict]:
        return [{"kind": c.kind, "elements": c.elements, "checks": sorted({f.check for f in c.findings})}
                for c in causes.group([f for f in findings if f.status not in runner.SETTLED])]

    return {
        "schema_version": 1, "run_id": str(run.id), "result": run.status, "report_url": f"{base_url}/runs/{run.id}/report",
        "violations": run.violations,  # verify: what must not have changed; with Robolectric: behaviour tests that did not pass
        "screens": [{
            "screen_id": rs.name, "result": rs.status,
            "checks": {"passed": rs.passed, "total": rs.total, "not_checked": not_checked_count(rs)},
            "findings": [{"screen_id": rs.name, **{k: getattr(f, k) for k in keys}} for f in sorted_findings(s, rs)],
            "causes": causes_of(sorted_findings(s, rs)),
        } for rs in run_screens(s, run.id)],
    }


def _data_url(path: Path, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


def standalone_html(store: Store, s: Session, run: Run) -> str:
    """One file with the images, styles and fonts inside: opens anywhere, without UI Match."""
    static = HERE / "static"
    fonts = re.sub(r"url\((fonts/[^)]+)\)", lambda m: f"url({_data_url(static / m[1], 'font/woff2')})", (static / "fonts.css").read_text())
    project = s.get(Project, run.project_id)
    data = run_view(store, s, run, lambda rs, what: _data_url(store.run_file(run.id, rs.id, what), "image/png"))
    for x in data["screens"]:
        x["href"] = f"#screen-{x['screen_id']}"
    return environment(language()).get_template("export.html").render(**data, project={"title": project.title}, standalone=True,
                                                  css=fonts + (static / "app.css").read_text(encoding="utf-8"),
                                                  js=script(language()))
