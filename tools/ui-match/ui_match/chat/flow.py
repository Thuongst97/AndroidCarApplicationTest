"""Where the agent is, as a flow chart. Worked out from what really ran, not from the plan that the model writes."""
from __future__ import annotations

import re

from ..models import Chat, ChatItem

# key, name, the tools that belong to it
STEPS = (
    ("design", "Đọc bản thiết kế", {"read_design", "find_frames"}),
    ("cases", "Lấy ảnh, tạo ca kiểm thử", {"take_screens", "update_screens", "drop_screens", "export_assets", "look_at", "regenerate"}),
    ("review", "Duyệt ca kiểm thử", {"ask_review"}),
    ("code", "Viết kiểm thử", set()),
    ("run", "Chạy, so với Figma", {"run_tests"}),
    ("ui", "Giao diện, bạn đưa cho trợ lý lập trình", {"hand_over"}),
    ("final", "Kiểm tra lần cuối", {"final_check"}),
    ("report", "Báo cáo, bạn nghiệm thu", set()),
)
ORDER = [k for k, *_ in STEPS]
WRITES = ("write_file", "edit_file")


def step_of(x: ChatItem) -> str | None:
    """None: looking around, which can belong to any step."""
    if x.name in WRITES:
        path = f"/{x.view.get('path') or x.args.get('path') or ''}".replace("\\", "/")
        if "/ui-match/behaviour/" in path:  # the name of the test that was written for a case is no change of the case
            return "code" if re.search(r"^\s*test:", str(x.args.get("new") or ""), re.M) else "cases"
        return "code" if "/src/" in path else None
    return next((k for k, _, tools in STEPS if x.name in tools), None)


def flow(chat: Chat, items: list[ChatItem]) -> list[dict]:
    """[{key, name, state: todo | now | wait | done | fail | old | skip, note, item, seconds, rounds}] of the design that was sent last.
    `old`: something before it changed, so it has to run again."""
    links = [i for i, x in enumerate(items) if x.role == "user" and "figma.com/" in x.text]
    tools = [x for x in items[links[-1] if links else 0:] if x.role == "tool" and not x.text.startswith("Refused: ")]
    rows = {k: {"key": k, "name": name, "state": "todo", "note": "", "item": None, "seconds": 0, "rounds": 0} for k, name, _ in STEPS}
    last = None
    for x in tools:
        key = step_of(x)
        if not key:
            continue
        r, last = rows[key], key
        if x.status == "waiting" and x.view.get("need") != "review":
            r["state"], r["item"] = "wait", x.id
            continue
        r["seconds"] += x.meta.get("seconds", 0)
        r["item"] = x.id
        r["state"] = {"running": "now", "waiting": "wait", "failed": "fail"}.get(x.status, "done")
        if key == "ui" and x.view.get("kind") == "handoff":
            r["state"], r["note"] = ("wait", f"{len(x.view['found'])} màn hình") if x.view["found"] else ("done", "")
        if key in ("run", "final") and x.status == "running":  # the numbers and the list are those of the run before
            r["note"] = ""
            if rows["ui"]["state"] == "wait":
                rows["ui"].update(state="done", note="")
        if key == "run" and x.view.get("kind") == "run":
            r["rounds"] += 1
            if rows["ui"]["state"] == "wait":  # the list was made for the run before
                rows["ui"].update(state="done" if x.view["result"] == "PASS" else "old", note="")
        if x.view.get("kind") == "run":
            good = sum(s["status"] == "PASS" for s in x.view["rows"])
            r["note"], r["state"] = f"{good}/{len(x.view['rows'])} đạt", "done" if x.view["result"] == "PASS" else "fail"
        elif key == "review" and x.status == "done":
            r["note"] = "Trợ lý tự duyệt" if x.view.get("agent") else ""
        elif key == "design" and x.view.get("kind") == "design":
            v = x.view
            r["note"] = f"{v['known']} đã có, {v['new']} khung mới" if "known" in v else f"{v['screens']} màn hình"
        if key in ("cases", "code", "design") and x.status == "done":
            for later in ORDER[ORDER.index(key) + 1:]:
                if rows[later]["state"] in ("done", "fail") and not (later == "code" and key == "cases"):
                    rows[later]["state"] = "old"
        if key == "code":
            path = x.view.get("path") or ""
            r["files"] = r.get("files", set()) | ({path} if x.status == "done" and "behaviour/" not in path else set())
            r["note"] = f"{len(r['files'])} tệp" if r["files"] else ""
        if key == "run" and x.status == "done":  # an older last check says nothing about this code
            rows["final"]["state"] = "old" if rows["final"]["state"] in ("done", "fail") else rows["final"]["state"]
    if chat.state == "working" and last and not any(r["state"] == "now" for r in rows.values()):
        # The model thinks: about tests or the list for the person after a FAIL, else about the step after the last one that is complete.
        failed = last in ("run", "final") and rows[last]["state"] == "fail"
        at = "report" if last == "ui" else "ui" if failed else "final" if last == "run" and rows[last]["state"] == "done" else last if rows[last]["state"] != "done" or last in ("cases", "code") else ORDER[ORDER.index(last) + 1]
        if at != "report":
            rows[at]["state"] = "now"
    elif chat.state == "working" and not last:
        rows["design" if links else "run"]["state"] = "now"
    done = next((rows[k] for k in ("final", "run") if rows[k]["state"] in ("done", "fail") and rows[k]["note"]), None)
    if done and chat.state != "working":
        rows["report"].update(state="wait" if done["key"] == "final" and done["state"] == "done" else "todo", item=done["item"])
    reached = max((i for i, k in enumerate(ORDER) if rows[k]["state"] != "todo"), default=-1)
    for k in ORDER[:reached]:  # for example no code: the app had these screens already
        rows[k]["state"] = "skip" if rows[k]["state"] == "todo" and k != "final" else rows[k]["state"]
    for r in rows.values():
        r.pop("files", None)
        r["seconds"] = round(r["seconds"])
    return list(rows.values())
