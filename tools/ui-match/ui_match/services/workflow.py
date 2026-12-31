"""The steps shared by the CLI and the web app: open a repository, sync, gen, confirm."""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image
from sqlmodel import Session

from ..models import Design, Project, Screen
from ..store import Store, UserError, add_design, create_project, latest_capture, latest_design, parse_spec, project_by_name, read_json, \
    screen_named, screens_of, spec_hash, text_of
from . import approvals, cases, codegen, figma, pipeline, progress
from .elements import COMPONENT
from .repo import RepoConfig, load_config, write_if_changed


def config_of(project: Project) -> RepoConfig | None:
    return load_config(Path(project.repo_dir)) if project.repo_dir else None


def open_repo(store: Store, s: Session, root: Path) -> Project:
    """Creates or refreshes the project declared in ui-match/screens.yaml."""
    config = load_config(root)
    project = project_by_name(s, config.project)
    if project and project.repo_dir and Path(project.repo_dir) != config.root and Path(project.repo_dir).is_dir():  # a folder that was moved keeps its project
        raise UserError(f"Dự án “{config.project}” đang gắn với kho mã khác: {project.repo_dir}. "
                        "Dùng --data để có cơ sở dữ liệu riêng cho kho mã này.")
    first_time = project is None or project.repo_dir is None
    project = project or create_project(s, config.project)
    project.repo_dir, project.package, project.figma_file = str(config.root), config.package, config.figma_file
    for x in config.screens:
        screen_named(s, project.id, x.id, create=True).figma_node = x.figma_node
    s.flush()
    if first_time:
        project.frame_unit = config.frame_unit
        approvals.approve_settings(project, "mặc định")
        import_repo(store, s, project)
    s.add(project)
    return project


def import_repo(store: Store, s: Session, project: Project) -> None:
    """Takes what is committed in ui-match/ as the truth: on a new machine, or after a git pull."""
    config = config_of(project)
    screens = screens_of(s, project.id)
    if config.approvals_path.is_file():
        approvals.load(project, screens, read_json(config.approvals_path))
    for x in screens:
        if not config.screen(x.name):
            continue
        spec = codegen.read_spec(config, x.name)
        png = config.spec_path(x.name, "png")
        last = latest_design(s, x.id)
        if spec and png.is_file() and (not last or last.spec_hash != spec_hash(spec)):
            add_design(store, s, x, png.read_bytes(), parse_spec(text_of(spec)), "figma")
    project.lock_hash = config.lock_hash()


def save_approvals(s: Session, project: Project) -> None:
    config = config_of(project)
    if config:
        s.flush()
        write_if_changed(config.approvals_path, text_of(approvals.export(project, screens_of(s, project.id))))


def capture_scale(store: Store, s: Session, project: Project) -> float:
    """Export images at the pixel size of the device, so that both images have the same detail."""
    captures = [c for x in screens_of(s, project.id) if (c := latest_capture(s, x.id))]
    if project.frame_unit == "px":
        return 1.0
    return max((c.density_dpi for c in captures), default=160) / 160


def on_background(png: bytes, color: str) -> bytes:
    """Figma leaves what is around a component transparent. The test shows the component on the same color."""
    with Image.open(io.BytesIO(png)) as im:
        whole = Image.alpha_composite(Image.new("RGBA", im.size, color), im.convert("RGBA")).convert("RGB")
    out = io.BytesIO()
    whole.save(out, "PNG")
    return out.getvalue()


def sync(store: Store, s: Session, project: Project, client: figma.FigmaClient, chosen: dict[str, str],
         file_key: str | None = None) -> list[Design]:
    """`chosen`: screen name -> Figma node id. Downloads everything first: all frames, or nothing."""
    key = file_key or project.figma_file
    if not key:
        raise UserError("Dự án chưa có liên kết tệp Figma.")
    if not chosen:
        raise UserError("Chưa chọn khung nào.")
    nodes = list(dict.fromkeys(chosen.values()))
    frames, images = client.screens(key, nodes, capture_scale(store, s, project))
    config = config_of(project)
    parts = {x.id: x.background for x in config.screens if x.component} if config else {}
    specs = {name: figma.to_spec(frames[node], name, key, project.frame_unit, project.density_dpi, background=parts.get(name))
             for name, node in chosen.items()}
    pictures = {name: on_background(images[node], parts[name]) if name in parts else images[node] for name, node in chosen.items()}
    designs = []
    for n, (name, node) in enumerate(chosen.items()):
        progress.report("write", n, len(chosen))
        screen = screen_named(s, project.id, name, create=True)
        screen.figma_node = node
        spec = specs[name]
        designs.append(add_design(store, s, screen, pictures[name], spec, "figma"))
        if config and config.screen(name):
            old, picture = codegen.read_spec(config, name), config.spec_path(name, "png")
            same = bool(old) and spec_hash(old) == spec_hash(spec)  # keeps Git quiet when nothing changed
            if not same:
                write_if_changed(config.spec_path(name), text_of(spec))
            if not same or not picture.is_file() or image_size(picture) != image_size(io.BytesIO(pictures[name])):
                picture.write_bytes(pictures[name])
    project.figma_file = key
    s.add(project)
    if config:
        from . import design  # it uses this module
        known = design.load(config)
        known["screens"] |= {name: design.look_of(frames[node]) for name, node in chosen.items() if config.screen(name)}
        design.save(config, known)
    return designs


def gen(s: Session, project: Project) -> list[str]:
    config = config_of(project)
    if not config:
        raise UserError("Dự án này chưa gắn với kho mã có ui-match/screens.yaml.")
    # Writing a new lock on top of an edited one would make the edit look legitimate.
    if project.lock_hash != config.lock_hash():
        raise UserError("ui-match.lock.json đã bị sửa ngoài UI Match. Khôi phục tệp từ Git, "
                        "hoặc bấm “Nạp lại từ kho mã” trong Cài đặt nếu thay đổi này đến từ đồng nghiệp.")
    _, changed = codegen.gen(config)
    project.lock_hash = config.lock_hash()
    s.add(project)
    save_approvals(s, project)
    return changed


def review_cases(store: Store, s: Session, project: Project, screen: Screen, by: str, notes: dict[str, str], seen: str, auto: list[str] | None = None) -> bool:
    """A person, or with `auto` the agent, read the test cases of a screen. Approving them also confirms the list of elements of a screen that
    is not built yet: there is nothing to match it with."""
    config = config_of(project)
    rows = cases.behaviour(config, screen.name) if config else []
    if seen != cases.content_hash(rows):
        raise UserError("Ca kiểm thử đã đổi sau khi bạn mở trang. Tải lại trang rồi duyệt lại.")
    approved = cases.review(project, screen.name, rows, by, notes, auto)
    s.add(project)
    if not config or not config.screen(screen.name):
        save_approvals(s, project)
        return approved
    spec, lock = codegen.read_spec(config, screen.name), config.read_lock()
    entry = lock["screens"].get(screen.name)
    # An empty screen may have been captured before the approval: that picture has nothing to match either.
    new = not latest_capture(s, screen.id) or not pipeline.has_composable(pipeline.sources(config), config.screen(screen.name))
    if approved and spec and entry and new and not codegen.removed_nodes(lock, screen.name, spec):
        flags = flags_of(screen, codegen.with_tags(spec, lock), entry["elements"])
        confirm_mapping(s, project, screen, by, [{"design_id": k, "capture_id": k, **v} for k, v in flags.items()], screen.masks)
    save_approvals(s, project)
    return approved


def confirm_mapping(s: Session, project: Project, screen: Screen, by: str, pairs: list[dict], masks: list[dict]) -> None:
    """A person checked the pairs. `pairs`: design_id, node_id, capture_id, required, ignored, dynamic."""
    by = by.strip()
    if not by:
        raise UserError("Nhập tên người xác nhận.")
    screen.mapping = {p["design_id"]: {k: p[k] for k in ("capture_id", "required", "ignored", "dynamic")} for p in pairs}
    screen.masks = masks
    approvals.approve_screen(project, screen, by)
    config = config_of(project)
    if config and config.screen(screen.name) and (spec := codegen.read_spec(config, screen.name)):
        gen(s, project)
        lock = config.read_lock()
        entry = lock["screens"][screen.name]
        for node in codegen.removed_nodes(lock, screen.name, spec):
            del entry["elements"][node]
        required = {p["design_id"]: p["required"] and not p["ignored"] for p in pairs}
        for e in entry["elements"].values():
            e["confirmed"] = True
            e["required"] = required.get(e["tag"], e["required"])
        project.lock_hash = config.write_lock(lock)
        s.add(project)
        gen(s, project)  # drops the constants of deleted layers
    s.add(screen)
    s.add(project)
    save_approvals(s, project)


def screen_design(store: Store, project: Project, design: Design) -> dict | None:
    """The spec of a design, with the tags of the lock file as element ids."""
    if not design.has_spec:
        return None
    spec = read_json(store.design_file(design.id, "json"))
    config = config_of(project)
    return codegen.with_tags(spec, config.read_lock()) if config else spec


def flags_of(screen: Screen, spec: dict, lock_elements: dict | None = None) -> dict[str, dict]:
    """Tagged layers are required until a person says otherwise."""
    required = {e["tag"]: e["required"] for e in (lock_elements or {}).values()}
    flags = {}
    for e in spec["elements"]:
        saved = screen.mapping.get(e["id"], {})
        flags[e["id"]] = {"required": saved.get("required", required.get(e["id"], codegen.is_tag(e["id"]) or e["id"] == COMPONENT)),
                          "ignored": saved.get("ignored", False), "dynamic": saved.get("dynamic", False)}
    return flags


def image_size(path: Path | io.BytesIO) -> tuple[int, int]:
    with Image.open(path) as im:
        return im.size
