"""The test cases of a screen. How it looks comes from the design, the same way every time. What it does is
written by the agent in ui-match/behaviour/<id>.yaml, and a person reviews both on one page."""
from __future__ import annotations

import re

import yaml

from ..models import Project, now
from ..store import UserError, spec_hash
from . import region
from .approvals import digest
from .repo import METHOD, RepoConfig

SOURCES = ("user", "figma", "assumed")
TEST = re.compile(r"[A-Za-z_][\w.]*#[^\s#]+")


# ---- What the screen does ----------------------------------------------------------------------------------

def behaviour(config: RepoConfig, screen_id: str) -> list[dict]:
    path = config.dir / "behaviour" / f"{screen_id}.yaml"
    if not path.is_file():
        return []
    where = f"ui-match/behaviour/{screen_id}.yaml"
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise UserError(f"{where} sai cú pháp: {e}") from None
    if data is None:
        return []
    if not isinstance(data, list):
        raise UserError(f"{where} phải là một danh sách ca kiểm thử.")
    rows = []
    for i, x in enumerate(data):
        x = x if isinstance(x, dict) else {}
        for key in ("id", "action", "expected", "source"):
            if isinstance(x.get(key), (bool, int, float)):  # YAML reads off, no and 12 as something else
                raise UserError(f"{where}: {key} của ca kiểm thử thứ {i + 1} phải đặt trong dấu ngoặc kép.")
            if not isinstance(x.get(key), str) or not x[key].strip():
                raise UserError(f"{where}: ca kiểm thử thứ {i + 1} thiếu {key}.")
        if not METHOD.fullmatch(x["id"]) or any(r["id"] == x["id"] for r in rows):
            raise UserError(f"{where}: id “{x['id']}” bị trùng hoặc không hợp lệ.")
        if x["source"] not in SOURCES:
            raise UserError(f"{where}: source của “{x['id']}” phải là user, figma hoặc assumed.")
        if x.get("test") is not None and not TEST.fullmatch(str(x["test"])):
            raise UserError(f"{where}: kiểm thử của “{x['id']}” phải có dạng com.example.ClimateScreenTest#tenTest.")
        rows.append({k: x[k].strip() for k in ("id", "action", "expected", "source")} | {"test": x.get("test")})
    return rows


def content_hash(rows: list[dict]) -> str:
    """Without the test: the agent adds it after the review."""
    return digest([{k: v for k, v in r.items() if k != "test"} for r in rows])


def review_of(project: Project, screen_id: str, rows: list[dict]) -> dict:
    """`state`: none (no cases), waiting (for a person), notes (for the agent), approved."""
    seen = project.approved.get(f"cases:{screen_id}") or {}
    current = seen.get("hash") == content_hash(rows)
    state = "none" if not rows and not (current and seen.get("notes")) else "waiting" if not current else "notes" if seen["notes"] else "approved"
    return {"state": state, "notes": seen.get("notes", {}), "by": seen.get("by")}


def review(project: Project, screen_id: str, rows: list[dict], by: str, notes: dict[str, str], auto: list[str] | None = None) -> bool:
    """`auto`: the agent approved it because a person allowed that; what it noticed. A note on a case, or on the whole screen (key ""), sends the cases back to the agent."""
    if not by.strip():
        raise UserError("Nhập tên người duyệt.")
    notes = {k: v.strip()[:1000] for k, v in notes.items() if v.strip() and (not k or any(r["id"] == k for r in rows))}
    project.approved = {**project.approved, f"cases:{screen_id}": {
        "hash": content_hash(rows), "by": by.strip()[:100], "at": now().strftime("%Y-%m-%dT%H:%M:%SZ"), "notes": notes, **({} if auto is None else {"auto": True, "warnings": auto})}}
    return not notes


def problems(project: Project, config: RepoConfig, screen_ids: list[str], passed: set[str] | None = None) -> list[str]:
    """For `verify`: every case was approved and has a test. With `passed`, that test also passed."""
    found = []
    for sid in screen_ids:
        rows = behaviour(config, sid)
        if review_of(project, sid, rows)["state"] in ("waiting", "notes"):
            found.append(f"Ca kiểm thử của {sid} chưa được người duyệt.")
            continue
        for r in rows:
            if not r["test"]:
                found.append(f"Ca kiểm thử {sid}/{r['id']} chưa có kiểm thử.")
            elif passed is not None and r["test"] not in passed:
                found.append(f"Ca kiểm thử {sid}/{r['id']}: không thấy kiểm thử {r['test']} đạt.")
    return found


# ---- What the screen looks like ----------------------------------------------------------------------------

def expected(spec: dict) -> list[dict]:
    """What each element must look like, in the order of the design."""
    rows = []
    for e in spec["elements"]:
        style = e.get("text_style") or {}
        rows.append({"id": e["id"], "text": e.get("text"), "bounds": e["bounds_dp"], "font_size": style.get("font_size_sp"),
                     "font_weight": style.get("font_weight"), "color": style.get("color")})
    return rows


def _cell(value) -> str:
    text = " ".join(str(value).split())
    return re.sub(r"([\\|`*_<>\[\]])", r"\\\1", text)


def markdown(screen_id: str, spec: dict, test: str) -> str:
    frame, figma = spec["frame"], spec.get("figma") or {}
    rows = []
    for n, e in enumerate(expected(spec), 1):
        b = e["bounds"]
        font = f"{e['font_size']:g} sp" if e["font_size"] else ""
        font += f", weight {e['font_weight']}" if e["font_weight"] else ""
        rows.append(f"| {n} | `{e['id']}` | {_cell(e['text']) if e['text'] else ''} | {b['x']:g}, {b['y']:g} | {b['w']:g} × {b['h']:g} "
                    f"| {font.removeprefix(', ')} | {e['color'] or ''} |\n")
    return (f"<!-- Generated by ui-match gen, do not edit -->\n# Test case: {screen_id}\n\n"
            f"![Expected result, from Figma](../specs/{screen_id}.png)\n\n"
            f"- Figma: https://www.figma.com/design/{figma.get('file_key')}?node-id={region.base(str(figma.get('node_id'))).replace(':', '-')}\n"
            f"- Frame: {frame['w']:g} × {frame['h']:g} {frame['unit']}\n"
            f"- Test: `{test}`\n"
            f"- Design: `{spec_hash(spec)[:19]}`\n\n"
            f"## Steps\n\n1. Show {'the component alone, in an area' if frame.get('background') else 'the screen on a device'} of the size of the frame.\n2. Capture it: `ui-match run --screen {screen_id} --build`.\n"
            f"3. Compare it with the picture above and the table below.\n\n"
            f"What a tap does is in `ui-match/behaviour/{screen_id}.yaml`, if there is such a file.\n\n"
            f"## Expected\n\nEvery element is there, with these values. Positions and sizes are in dp.\n\n"
            f"| # | Element | Text | x, y | Size | Font | Text colour |\n|---|---|---|---|---|---|---|\n{''.join(rows)}")
