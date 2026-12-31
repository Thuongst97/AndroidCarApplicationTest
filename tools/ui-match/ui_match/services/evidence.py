"""What a report can prove, written down when the run ends: later changes in the repository must not change an old report."""
from __future__ import annotations

import hashlib

from sqlmodel import Session, select

from ..models import Design, Project, Run, RunScreen, Screen
from ..store import Store, latest_design
from ..i18n import t
from . import cases, codegen, design, handoff, normalize, pipeline, region, robolectric
from .repo import RepoConfig

AGENT = "UI Match agent"  # stands where the name of a person stands


def figma_url(spec: dict | None) -> str | None:
    figma = (spec or {}).get("figma") or {}
    return f"https://www.figma.com/design/{figma['file_key']}?node-id={region.base(str(figma['node_id'])).replace(':', '-')}" if figma.get("file_key") and figma.get("node_id") else None


def collect(store: Store, s: Session, run: Run, project: Project, config: RepoConfig, behaviour: dict[str, str | None] | None) -> dict:
    """`behaviour`: test and why it did not pass; None when they did not run."""
    screens, states = {}, pipeline.status(store, s, project, config)
    for rs in s.exec(select(RunScreen).where(RunScreen.run_id == run.id)):
        row = s.get(Design, rs.design_id) if rs.design_id else None
        mark = project.approved.get(f"cases:{rs.name}") or {}
        rows = cases.behaviour(config, rs.name)
        fresh = mark.get("hash") == cases.content_hash(rows)
        screens[rs.name] = {
            "figma": figma_url(codegen.read_spec(config, rs.name)), "taken": row and row.created.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "approved": {k: mark.get(k) for k in ("by", "at", "auto", "warnings")} if fresh and not mark.get("notes") else None,
            "cases": [{k: r[k] for k in ("action", "expected", "source", "test")} | {"why": (behaviour or {}).get(r["test"]) or "", "result": None if behaviour is None or not r["test"] or r["test"] not in behaviour else "FAIL" if behaviour[r["test"]] else "PASS"} for r in rows]}
    return {"here": run.serial == robolectric.SERIAL, "final": run.kind == "verify", "link": design.load(config)["link"], "screens": screens,
            "missing": missing_of(config, states, behaviour), "app": handoff.record(config, states)}


def missing_of(config: RepoConfig, rows: list[dict], behaviour: dict[str, str | None] | None) -> dict:
    """What nobody wrote yet, in the whole app and not only in the screens of this run. A screen that is left out of a run
    must not look as if it were fine. `rows`: pipeline.status. The agent writes `tests` and `cases`; `ui` is for the person, see handoff."""
    states = {r["screen_id"]: r["state"] for r in rows}
    known = {name: cases.behaviour(config, name) for name in states}
    return {"ui": [name for name, state in states.items() if state == "NEW"],
            "tests": [{"screen": name, "id": r["id"], "action": r["action"]} for name, own in known.items() for r in own
                      if not r["test"] or robolectric.NO_TEST in ((behaviour or {}).get(r["test"]) or "")],
            "cases": [name for name, own in known.items() if not own]}


def request(run_id: int, todo: dict) -> str:
    """What the button under the list says to the agent, in the name of the person who pressed it."""
    lines = [t(f"Viết phần kiểm thử còn thiếu trong báo cáo lần chạy {run_id}:")]
    if todo["tests"]:
        names = ", ".join(x["screen"] + "/" + x["id"] for x in todo["tests"])
        lines.append("- " + t(f"Viết kiểm thử cho các ca kiểm thử: {names}."))
    if todo["cases"]:
        lines.append("- " + t(f"Thêm ca kiểm thử hành vi cho: {', '.join(todo['cases'])}."))
    return "\n".join(lines)


def suspicious(store: Store, s: Session, screens: list[Screen], config: RepoConfig, names: list[str]) -> dict[str, list[str]]:
    """What a person would notice at the first look at a reference picture. Nothing here stops the agent: the report shows it."""
    seen, sizes = {}, {}
    for x in screens:
        row = latest_design(s, x.id)
        file = row and store.design_file(row.id)
        if not file or not file.is_file():
            continue
        picture = normalize.load_rgb(file)
        seen[x.name] = (hashlib.sha256(picture.tobytes()).hexdigest(), float(picture.std()))
        spec, declared = codegen.read_spec(config, x.name), config.screen(x.name)
        if spec and declared and not declared.component:
            sizes[x.name] = (round(spec["frame"]["w"]), round(spec["frame"]["h"]))
    usual = max(set(sizes.values()), key=list(sizes.values()).count) if sizes else None
    found = {}
    for name in names:
        if name not in seen:
            continue
        rows, spec = [], codegen.read_spec(config, name)
        digest, spread = seen[name]
        if twin := next((n for n, (d, _) in seen.items() if n != name and d == digest), None):
            rows.append(f"Ảnh mẫu giống hệt ảnh của {twin}.")
        if spread < 2:
            rows.append("Ảnh mẫu gần như chỉ có một màu.")
        if name in sizes and list(sizes.values()).count(usual) > 1 and sizes[name] != usual:
            rows.append(f"Ảnh mẫu có cỡ {sizes[name][0]} × {sizes[name][1]}, các màn hình khác là {usual[0]} × {usual[1]}.")
        if spec and len(spec["elements"]) < 2:
            rows.append("Bản thiết kế có dưới 2 thành phần để so.")
        if rows:
            found[name] = rows
    return found
