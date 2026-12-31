"""What the app does not have yet, for the person to copy to the agent that writes the UI. UI Match itself writes test cases, tests and reports,
never the UI of the app."""
from __future__ import annotations

from pathlib import Path

from sqlmodel import Session, select

from .. import views
from ..i18n import t
from ..models import Finding, Project, Run, RunScreen
from ..store import Store, screens_of
from . import codegen, pipeline
from .repo import RepoConfig

ABSENT = "presence"


def places(config: RepoConfig, name: str) -> dict:
    """Where the UI of a screen is, or belongs."""
    declared = config.screen(name)
    if not declared:
        return {}
    file = next((p for p, text in pipeline.sources(config).items() if declared.name in text and pipeline.declares({p: text}, declared)),
                config.root.joinpath(config.main_source, *declared.package.split("."), f"{declared.name}.kt"))
    return {"composable": declared.composable, "file": Path(file).relative_to(config.root).as_posix(), "tags": f"{declared.group}Tags",
            "call": "" if declared.render else f"{declared.name}({declared.fixture or ''})"}


def labels(config: RepoConfig, name: str) -> dict[str, dict]:
    """Tag: the text that a person sees in it, and its place in dp."""
    spec = codegen.read_spec(config, name)
    return {e["id"]: {"text": e.get("text") or "", "at": e["bounds_dp"]} for e in codegen.with_tags(spec, config.read_lock())["elements"]} if spec else {}


def record(config: RepoConfig, states: list[dict]) -> dict:
    """Kept with a run, because the app may be another one when somebody opens the report. `states`: pipeline.status."""
    found = {}
    for r in states:
        texts = labels(config, r["screen_id"])
        found[r["screen_id"]] = {**places(config, r["screen_id"]), "new": r["state"] == "NEW", "absent": [{"id": x, **texts.get(x, {"text": "", "at": None})} for x in r["missing_tags"]]}
    return found


def rows(s: Session, compared: list[RunScreen], known: dict, evidence: dict) -> list[dict]:
    """[{screen, new, absent, wrong, tests, error, composable, file, tags, figma}] of the screens where the app has to change.
    `known`: record(...). `evidence`: of the run, for the behaviour cases."""
    found = []
    drawn = {rs.name: rs for rs in compared}
    for name in dict.fromkeys([*known, *drawn]):
        at, rs = known.get(name, {}), drawn.get(name)
        own = evidence.get("screens", {}).get(name, {})
        row = {"screen": name, "new": at.get("new", False), "absent": at.get("absent", []) if at.get("new") else [], "wrong": [], "error": "", "figma": own.get("figma"),
               "tests": [{k: c.get(k) or "" for k in ("action", "expected", "test", "why")} for c in own.get("cases", []) if c["result"] == "FAIL" or at.get("new")],
               **{k: at.get(k, "") for k in ("composable", "file", "tags", "call")}}
        if rs and rs.status == "ERROR" and rs.design_id and not row["new"]:  # without a design it is not the app that lacks something
            row["error"] = rs.error or ""
        if rs and rs.status == "FAIL" and not row["new"]:
            open_ = [f for f in s.exec(select(Finding).where(Finding.run_screen_id == rs.id)) if f.status not in pipeline.SETTLED]
            open_.sort(key=lambda f: (views.SEVERITY_ORDER[f.severity], f.id))
            row["absent"] = [{"id": f.element_id, "text": f.label or "", "at": f.design_bounds} for f in open_ if f.check == ABSENT]
            for f in (f for f in open_ if f.check != ABSENT):
                row["wrong"].append({**{k: getattr(f, k) for k in ("element_id", "check", "severity", "expected", "actual", "unit", "status", "design_bounds", "device_bounds")}, "text": f.label or ""})
        if row["new"] or row["absent"] or row["wrong"] or row["tests"] or row["error"]:
            found.append(row)
    return sorted(found, key=lambda r: not r["new"])


def of_run(s: Session, run: Run, compared: list[RunScreen]) -> list[dict]:
    evidence = run.evidence or {}
    if "app" not in evidence:  # a run without a repository, or of an older version
        return []
    names = {rs.name for rs in compared}
    return rows(s, compared, {k: v for k, v in evidence["app"].items() if v["new"] or k in names}, evidence)


def now(store: Store, s: Session, project: Project, config: RepoConfig) -> list[dict]:
    """The same for the whole app as it is, with the newest result of each screen."""
    known, compared, evidence = record(config, pipeline.status(store, s, project, config)), [], {"screens": {}}
    for screen in screens_of(s, project.id):
        if screen.name in known and (last := pipeline.latest_result(s, screen)):
            compared.append(last[1])
            evidence["screens"][screen.name] = (last[0].evidence or {}).get("screens", {}).get(screen.name, {})
    return rows(s, compared, known, evidence)


# ---- For the other agent ----------------------------------------------------------------------------------------

def _named(x: dict) -> str:
    at = x["at"]
    return x["id"] + (f" “{x['text']}”" if x["text"] else "") + (f": x {views.number(at['x'])}, y {views.number(at['y'])}, {views.number(at['w'])} × {views.number(at['h'])} dp" if at else "")


def _wrong(f: dict) -> str:
    v = views.finding({**f, "id": 0, "design_bounds": f["design_bounds"], "device_bounds": f["device_bounds"]}, 0, 1, 1)
    name = f["element_id"] + (f" “{f['text']}”" if f["text"] else "")
    return t(f"{name}, {v['check_text']}: cần {v['expected_text']}, đang là {v['actual_text']}")


def text(found: list[dict]) -> str:
    """Everything the other agent needs, in the language of the person who copies it."""
    if not found:
        return ""
    out = [t("Viết hoặc sửa giao diện Jetpack Compose của các màn hình dưới đây cho khớp Figma."), "",
           "- " + t("Chỉ sửa mã giao diện. Không sửa kiểm thử, thư mục ui-match hay tệp được sinh."),
           "- " + t("Gắn testTag cho từng thành phần bằng hằng số có sẵn trong tệp Tags của màn hình.")]
    for r in found:
        out += ["", f"## {r['screen']}: " + t("chưa có giao diện" if r["new"] else "cần sửa")]
        if r["composable"]:
            out.append("- " + t(f"Hàm: {r['composable']}, trong {r['file']}"))
            out.append("- " + t(f"Thẻ: {r['tags']}"))
            if r["call"]:
                out.append("- " + t(f"Phải gọi được như kiểm thử: {r['call']}"))
        out.append("- " + t(f"Số đo và ảnh mẫu: ui-match/specs/{r['screen']}.json, ui-match/specs/{r['screen']}.png"))
        if r["figma"]:
            out.append(f"- Figma: {r['figma']}")
        if r["error"]:
            out.append("- " + t(f"Lỗi khi chạy: {t(r['error'])}"))
        if r["absent"]:
            out += ["", t("Thành phần chưa có:"), *(f"- [ ] {_named(x)}" for x in r["absent"])]
        if r["wrong"]:
            out += ["", t("Thành phần khác Figma:"), *(f"- [ ] {_wrong(f)}" for f in r["wrong"])]
        if r["tests"]:
            out += ["", t("Kiểm thử hành vi phải đạt:"), *(f"- [ ] {x['action']}: {x['expected']}" + (f" ({x['test']})" if x["test"] else "") for x in r["tests"])]
    return "\n".join(out) + "\n"
