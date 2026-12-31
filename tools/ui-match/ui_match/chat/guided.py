"""The chat without a language model: always the same steps, chosen by rules. It answers like a model does, so that everything
else is the same. It cannot write code or understand a free sentence, and says so."""
from __future__ import annotations

import json
import re

from ..i18n import t
from ..llm import LLM, Message, Reply, ToolCall
from ..services import pick, start
from .tools import OLD

LINK = re.compile(r"https?://(?:[\w-]+\.)?figma\.com/\S+")
RUN = re.compile(r"(?i)\b(chạy|chay|run|test|so sánh|compare|kiểm tra|check)\b")
GO_ON = re.compile(r"(?i)^\W*(tiếp|tiep|tiếp tục|làm tiếp|continue|go on|go|ok|oke|okay|làm đi|lam di)\b")
STEPS = ("Đọc design và nhận ra các màn hình", "Lấy ảnh mẫu, tạo test case", "Lấy icon và ảnh", "Bạn duyệt ảnh và test case", "Chạy test, so với Figma")
MOST = 40
NOT_DONE, STOPPED = "Not done.", "Stopped before it was finished."  # results of calls that never ran


class Guided(LLM):
    supports_images = False

    def __init__(self, auto: bool = False):
        self.auto = auto

    def chat(self, messages: list[Message], tools: list[dict]) -> Reply:
        said = [(i, m.text) for i, m in enumerate(messages) if m.role == "user"]
        begin, kind = next(((i, "design" if LINK.search(x) else "run") for i, x in reversed(said) if LINK.search(x) or RUN.search(x)), (None, None))
        if begin is None or said[-1][0] != begin and not GO_ON.search(said[-1][1]) and not any(m.role == "tool" for m in messages[said[-1][0]:]):
            return Reply(t(HELP))
        names = {c.id: c.name for m in messages[begin:] for c in m.tool_calls}
        done: dict[str, str] = {}
        for i, m in enumerate(messages):
            if m.role == "tool" and i > begin and not m.text.startswith((NOT_DONE, STOPPED)) and (i > said[-1][0] or value(m.text) is not None):  # "go on" tries again what failed
                done[names.get(m.tool_call_id, "")] = m.text
        self.steps = STEPS if kind == "design" else STEPS[4:]
        return self.design(done, LINK.search(messages[begin].text)[0].rstrip(").,;")) if kind == "design" else self.run(done)

    # ---- One step at a time ----------------------------------------------------------------------------------

    def step(self, tool: str, at: int, **args) -> Reply:
        """With the plan, so that the person sees where it is."""
        plan = {"steps": [{"text": t(x), "state": "done" if i < at else "now" if i == at else "todo"} for i, x in enumerate(self.steps, len(STEPS) - len(self.steps))]}
        return Reply(tool_calls=[ToolCall("plan", plan, f"plan-{tool}"), ToolCall(tool, args, f"do-{tool}")])

    def finish(self, text: str, whole: bool = False) -> Reply:
        """The last words. The plan is complete only when everything ran."""
        self.last_plan = [{"text": t(x), "state": "done"} for x in self.steps] if whole else None
        return Reply(text)

    def design(self, done: dict[str, str], link: str) -> Reply:
        if "read_design" not in done:
            return self.step("read_design", 0, link=link)
        read = value(done["read_design"])
        if read is None:
            return Reply(done["read_design"])
        frames = read.get("screens" if read["case"] == "new" else "new", [])
        chosen = choose(frames, read.get("beside", []) if read["case"] == "new" else [])
        changed = [r["screen_id"] for r in read["screens"] if r["status"] not in ("same", "gone")] if read["case"] == "known" else []
        if changed and "update_screens" not in done:
            return self.step("update_screens", 1, screens=changed)
        if chosen and "take_screens" not in done:
            return self.step("take_screens", 1, screens=chosen)
        for name in ("update_screens", "take_screens"):
            if name in done and value(done[name]) is None:
                return Reply(done[name])
        if not chosen and read["case"] == "new":
            return Reply(t("Không thấy frame nào có cỡ của một màn hình trong link này. Gửi link của trang hoặc của frame lớn chứa các màn hình, hoặc chọn bằng tay ở trang Thiết kế."))
        if (chosen or changed) and "export_assets" not in done:
            return self.step("export_assets", 2)
        if "ask_review" not in done:
            return self.step("ask_review", 3)
        seen = value(done["ask_review"])
        return Reply(done["ask_review"]) if seen is None else self.run(done, [x["screen_id"] for x in seen["edit"]])

    def run(self, done: dict[str, str], edit: list[str] = ()) -> Reply:
        if "status" not in done:
            return self.step("status", 4)
        if value(done["status"]) is None:
            return Reply(done["status"])
        rows = {r["screen_id"]: r for r in value(done["status"])["screens"]}
        built = [n for n, r in rows.items() if r["state"] != "NEW" and n not in edit]
        new = [n for n, r in rows.items() if r["state"] == "NEW" and n not in edit]
        if built and "run_tests" not in done:
            return self.step("run_tests", 4, screens=built)
        parts = []
        if "run_tests" in done:
            ran = value(done["run_tests"])
            if ran is None:
                return Reply(done["run_tests"])
            count = {k: sum(x["result"] == k for x in ran["screens"]) for k in ("PASS", "FAIL", "ERROR")}
            parts.append(t(f"Đã chạy {len(ran['screens'])} màn hình: {count['PASS']} PASS, {count['FAIL']} FAIL, {count['ERROR']} lỗi."))
            if count["FAIL"]:
                parts.append(t("Bấm vào từng màn hình ở trên để xem chỗ khác nhau."))
            if self.auto and ran["result"] == "PASS":
                if "final_check" not in done:
                    return self.step("final_check", 4)
                if value(done["final_check"]) and value(done["final_check"])["result"] == "PASS":
                    parts.append(t("Đã kiểm tra lần cuối. Mở báo cáo ở trên để xem bằng chứng rồi bấm Verify."))
        if new:
            parts.append(t(f"{len(new)} màn hình chưa có UI trong app: {', '.join(new[:12])}. Để agent tự viết test và code Compose thì cần kết nối LLM."))
        if edit:
            parts.append(t(f"Có góp ý cho {', '.join(edit[:12])}. Sửa theo góp ý cần LLM đọc hiểu, hoặc chọn lại frame ở trang Thiết kế."))
        return self.finish("\n\n".join(parts) or t("Mọi thứ đã khớp, không có gì phải làm."), whole=not new and not edit and "run_tests" in done)


HELP = ("Dán link Figma vào đây: agent đọc design, tự nhận ra các màn hình, lấy ảnh mẫu và tạo test case, rồi đưa ảnh cho bạn duyệt. "
        "Nhắn “chạy test” để so lại các màn hình đã có với Figma. Muốn nói chuyện tự do và để agent viết code Compose thì bấm “Kết nối LLM”.")


def value(text: str) -> dict | None:
    """None: the tool failed and `text` says why."""
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def choose(screens: list[dict], beside: list[dict]) -> list[dict]:
    """Every frame that looks like a screen, and the popups. The person removes what is too much."""
    wanted = [f for f in screens if not f.get("screen_id") and not OLD.search(" ".join((f["name"], f.get("title", ""), f.get("path", ""))))]
    wanted += [f for f in beside if pick.POPUP.search(f"{f['name']} {f.get('title', '')}") and not f.get("screen_id")]
    used, found = set(), []
    for f in wanted[:MOST]:
        name = (f.get("title") or f["name"].rpartition(" / ")[2] or f["name"]).strip()
        name = name if re.search(r"[^\W\d_]", name) else f["name"]
        plain, n = name, 2
        while start.screen_id(name, set()) in used:
            name, n = f"{plain} {n}", n + 1
        used.add(start.screen_id(name, set()))
        found.append({"name": name, "node": f["node"]})
    return found
