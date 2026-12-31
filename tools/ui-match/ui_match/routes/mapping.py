from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from .. import views
from ..i18n import t
from ..models import Project, Screen
from ..services import codegen, matching, normalize, report, runner, workflow
from ..services.report import when
from ..store import Store, UserError, latest_capture, latest_design, read_json, screen_named, screens_of
from .common import S, St, find, page, statuses

router = APIRouter()


def _area(project: Project, capture, spec: dict | None) -> tuple[float, float, dict]:
    """Size of the whole capture in dp, and what is cut from it."""
    w, h = (normalize.px_to_dp(v, capture.density_dpi) for v in (capture.width_px, capture.height_px))
    return w, h, normalize.insets_of(project.insets, spec).capture_cut()


def _pairs(project: Project, screen: Screen, spec: dict, elements: list[dict], lock: dict) -> list[matching.Pair]:
    """What UI Match would pair, with what a person decided before."""
    cut = normalize.insets_of(project.insets, spec)

    def moved(items, off):
        return [{**e, "bounds_dp": {**e["bounds_dp"], "x": e["bounds_dp"]["x"] - off["left"], "y": e["bounds_dp"]["y"] - off["top"]}} for e in items]
    return matching.match(moved(spec["elements"], cut.design_cut()), moved(elements, cut.capture_cut()), screen.mapping, {n: e["tag"] for n, e in lock.items()})[0]


@router.get("/projects/{project_id}/mapping")
def mapping_page(request: Request, project_id: int, s: S, store: St, screen: str | None = None):
    project = find(s, Project, project_id)
    rows = screens_of(s, project.id)
    current = next((x for x in rows if x.name == screen), rows[0] if rows else None)
    context = {"project": project, "page": "mapping", "screens": [x.name for x in rows], "screen_id": current and current.name,
               "design": None, "capture": None}
    if not current:
        return page(request, "mapping.html", **context)
    design, capture = latest_design(s, current.id), latest_capture(s, current.id)
    spec = workflow.screen_design(store, project, design) if design else None
    config = workflow.config_of(project)
    in_flow = bool(config and config.screen(current.name))
    lock = config.read_lock()["screens"].get(current.name, {}).get("elements", {}) if in_flow else {}
    if design:
        context["design"] = {"version": design.version, "image_url": f"/designs/{design.id}/image", "has_spec": bool(spec),
                             "shape": views.shape(*workflow.image_size(store.design_file(design.id)))}
    pairs, elements = [], []
    if capture:
        w, h, by = _area(project, capture, spec)
        data = read_json(store.capture_file(capture.id, "json"))
        elements = data["elements"]
        context["capture"] = {"image_url": f"/captures/{capture.id}/image", "label": f"{capture.device or 'Device'}, {when(capture.created)}"}
        context["masks"] = [{"box": views.box({**m, "x": m["x"] + by["left"], "y": m["y"] + by["top"]}, w, h)} for m in current.masks]
        context["masks"] = [m for m in context["masks"] if m["box"]]
    if spec:
        dw, dh = normalize.frame_dp(spec, project.density_dpi or 160)
        context["design"]["width"] = dw
        found = _pairs(project, current, spec, elements, lock)
        flags = workflow.flags_of(current, spec, lock)
        original_d, original_c = ({e["id"]: e["bounds_dp"] for e in x} for x in (spec["elements"], elements))
        for p in found:
            d = p.design
            is_new = in_flow and codegen.is_tag(d["id"]) and not lock.get(d.get("node_id"), {}).get("confirmed")
            taken = any(e["tag"] == d["id"] for n, e in lock.items() if n not in {x.get("node_id") for x in spec["elements"]})
            note = ("Lớp được vẽ lại trong Figma, dùng lại thẻ cũ" if taken else "Mới, cần xác nhận") if is_new else None
            pairs.append({"design_id": d["id"], "node_id": d.get("node_id"), "text": d["text"], "capture_id": p.capture and p.capture["id"],
                          "design_box": views.box(original_d[d["id"]], dw, dh),
                          "capture_box": p.capture and views.box(original_c[p.capture["id"]], w, h),
                          "confidence": p.confidence, "method": p.method, "note": note, **flags[d["id"]]})
            if p.capture is None and codegen.is_tag(d["id"]) and d["text"] and \
                    any(matching.normalize_text(e["text"]) == matching.normalize_text(d["text"]) for e in elements):
                pairs[-1]["hint"] = "Thiết bị có chữ này. Có thể ứng dụng chưa gắn testTag cho phần tử."
        order = {"none": 0, "likely": 1, "sure": 2}
        pairs.sort(key=lambda p: (p["note"] is None, order[p["confidence"]]))
        used = {p["design_id"] for p in pairs}
        if last := report.last_results(store, s, project, current):
            rs, results = last
            context["run_id"] = rs.run_id
            context["compared"] = {**{f"{k}_url": f"/run-screens/{rs.id}/{k}.png" for k in ("design", "device", "diff")},
                                   "look": runner.look(store, s, project, rs), "score": {"kind": rs.kind}, "run": rs.run_id}
            for p in pairs:
                p["result"] = results.get(p["design_id"])
        context["removed"] = [e["tag"] for e in codegen.removed_nodes({"screens": {current.name: {"elements": lock}}}, current.name, spec).values()
                              if e["tag"] not in used]
    return page(request, "mapping.html", **context, pairs=pairs, capture_ids=[e["id"] for e in elements], unconfirmed=len(_unconfirmed(store, s, project)))


def _confirm(s, project: Project, screen: Screen, by: str, pairs: list[dict], masks: list[dict], waiting: bool) -> None:
    for p in pairs:
        # Nothing to pair with yet (a screen that is not implemented): expect the generated tags. And in a repository,
        # not implemented yet is not the same as "not on the device": keep looking for the tag.
        if waiting or project.repo_dir and p["capture_id"] is None and p["required"]:
            p["capture_id"] = p["design_id"]
    workflow.confirm_mapping(s, project, screen, by, pairs, masks)


def _unconfirmed(store: Store, s, project: Project) -> list[Screen]:
    """Screens with a picture of the app whose pairs no person has confirmed."""
    steps = {r["screen_id"]: r["needs_confirmation"] for r in statuses(store, s, project)}
    return [x for x in screens_of(s, project.id) if steps.get(x.name, f"screen:{x.name}" not in project.approved)
            and latest_capture(s, x.id) and (d := latest_design(s, x.id)) and d.has_spec]


class ConfirmAllIn(BaseModel):
    by: str


@router.post("/projects/{project_id}/mappings/all")
def confirm_all(project_id: int, body: ConfirmAllIn, s: S, store: St):
    """The pairs as the pages show them, for every screen that waits. Masks stay as they are."""
    project = find(s, Project, project_id)
    config, screens = workflow.config_of(project), _unconfirmed(store, s, project)
    for screen in screens:
        lock = config.read_lock()["screens"].get(screen.name, {}).get("elements", {}) if config and config.screen(screen.name) else {}
        capture = latest_capture(s, screen.id)
        spec = workflow.screen_design(store, project, latest_design(s, screen.id))
        found = _pairs(project, screen, spec, read_json(store.capture_file(capture.id, "json"))["elements"], lock)
        flags = workflow.flags_of(screen, spec, lock)
        _confirm(s, project, screen, body.by, [{"design_id": p.design["id"], "node_id": p.design.get("node_id"), "capture_id": p.capture and p.capture["id"],
                                                **flags[p.design["id"]]} for p in found], screen.masks, waiting=False)
    s.commit()
    return {"message": t(f"Đã xác nhận {len(screens)} màn hình."), "screens": [x.name for x in screens]}


class PairIn(BaseModel):
    design_id: str
    node_id: str | None = None
    capture_id: str | None = None
    required: bool = False
    dynamic: bool = False
    ignored: bool = False


class Box(BaseModel):
    """Percent of the captured image, as drawn on the page."""
    x: float = Field(ge=0, le=100)
    y: float = Field(ge=0, le=100)
    w: float = Field(gt=0, le=100)
    h: float = Field(gt=0, le=100)


class MappingIn(BaseModel):
    screen_id: str
    by: str
    pairs: list[PairIn]
    masks: list[Box] = []


@router.put("/projects/{project_id}/mappings")
def put_mapping(project_id: int, body: MappingIn, s: S, store: St):
    project = find(s, Project, project_id)
    screen = screen_named(s, project.id, body.screen_id)
    capture, design = latest_capture(s, screen.id), latest_design(s, screen.id)
    masks = screen.masks
    if capture:
        w, h, by = _area(project, capture, workflow.screen_design(store, project, design) if design else None)
        masks = [{"x": round(m.x * w / 100 - by["left"], 1), "y": round(m.y * h / 100 - by["top"], 1),
                  "w": round(m.w * w / 100, 1), "h": round(m.h * h / 100, 1)} for m in body.masks]
    taken = [p.capture_id for p in body.pairs if p.capture_id]
    if twice := {x for x in taken if taken.count(x) > 1}:
        raise UserError(f"“{sorted(twice)[0]}” đang được ghép với hai lớp. Mỗi thành phần chỉ ghép một lần.")
    pairs = [p.model_dump() for p in body.pairs]
    _confirm(s, project, screen, body.by, pairs, masks, waiting=bool(design and design.has_spec and not capture))
    s.commit()
    return {"message": t(f"Đã lưu, {len(pairs)} cặp do {body.by.strip()} xác nhận.")}
