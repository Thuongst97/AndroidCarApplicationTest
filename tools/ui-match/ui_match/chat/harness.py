"""What keeps the model on the way, whichever model it is. The model proposes a step; these rules decide whether it is done.

Everything is worked out from the saved rows of the chat, so a restart of the web app changes nothing. Three moments:
`refuse` before a tool runs, `unfinished` when the model wants to stop, and `History` for what the model reads."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ..models import ChatItem
from ..store import UserError

ROOM = 160_000  # characters of the conversation that a model gets until it says that this is too much
SMALLEST = 12_000
REFUSED = "Refused: "
SAME = 2  # times that a call may give the same answer
FAILED = 8  # calls in a row that did not work
BROKEN = 6  # runs in a row that did not build
ROUNDS = 5  # runs of a screen that is built and differs: the first one, three repairs, and one that a person sees
CHANGES = {"write_file", "edit_file", "take_screens", "update_screens", "export_assets", "regenerate", "use_app", "drop_screens"}
ANSWERS = {"plan", "ask_person"}  # never wrong to call again
CONTEXT = ("context", "maximum", "too long", "too large", "token limit", "exceed", "num_ctx")


class Stuck(Exception):
    """The agent does not get any further by itself."""


def turn_of(items: list[ChatItem]) -> list[ChatItem]:
    """The rows since the person last wrote: every limit starts again with a new message."""
    last = max((i for i, x in enumerate(items) if x.role == "user"), default=-1)
    return items[last + 1:]


def key(name: str, args: dict) -> str:
    return name + json.dumps(args, sort_keys=True, ensure_ascii=False)


# ---- Before a tool runs -------------------------------------------------------------------------------------

def refuse(name: str, args: dict, turn: list[ChatItem]) -> str | None:
    """Why this call would not help. The model reads it and must do something else."""
    done = [x for x in turn if x.role == "tool" and x.status in ("done", "failed")]
    since = done[max((i for i, x in enumerate(done) if x.name in CHANGES and x.status == "done"), default=-1) + 1:]
    if name not in ANSWERS:
        before = [x.text for x in since if key(x.name, x.args) == key(name, args) and not x.text.startswith(REFUSED)]
        if len(before) >= SAME and len(set(before[-SAME:])) == 1:
            return "the same call gave the same result twice, and nothing changed since. Use that result, do something else, or tell the person what is in the way."
    if name == "run_tests":
        rounds = tries(done)
        over = [n for n in args.get("screens") or rounds if rounds.get(n, 0) >= ROUNDS]
        if over:
            return f"{', '.join(over)} was compared {ROUNDS} times. Running it again changes nothing. Call hand_over, and tell the person what still differs."
    return None


def tries(done: list[ChatItem]) -> dict[str, int]:
    """Screen: how often it was drawn and still differed."""
    count: dict[str, int] = {}
    for x in done:
        if x.name == "run_tests":
            for r in x.view.get("rows", []):
                if r["status"] == "FAIL" and str(r.get("percent") or "0") != "0":
                    count[r["name"]] = count.get(r["name"], 0) + 1
    return count


def check_stuck(turn: list[ChatItem]) -> None:
    done = [x for x in turn if x.role == "tool" and x.name not in ANSWERS and x.status in ("done", "failed")]
    row = 0
    for x in reversed(done):
        if x.status != "failed" or x.view.get("kind") == "run":
            break
        row += 1
    if row >= FAILED or len(done) >= 3 and all(x.text.startswith(REFUSED) for x in done[-3:]):
        raise Stuck(done[-1].text.removeprefix(REFUSED)[:400])
    runs = [x for x in done if x.name in ("run_tests", "final_check")]
    if len(runs) >= BROKEN and all(x.view.get("result") == "ERROR" for x in runs[-BROKEN:]):
        raise Stuck("Ứng dụng vẫn chưa biên dịch được sau nhiều lần sửa.")


# ---- When the model wants to stop ----------------------------------------------------------------------------

def unfinished(turn: list[ChatItem], plan: list[dict], has_screens: bool, auto: bool = False) -> tuple[str, str] | None:
    """(reason, what the model is told). Each reason comes once: the model may have a good answer to it."""
    said = {x.view.get("reason") for x in turn if x.role == "note"}
    done = [x for x in turn if x.role == "tool" and x.status in ("done", "failed")]
    code = [i for i, x in enumerate(done) if x.name in ("write_file", "edit_file") and x.status == "done" and "/src/" in f"/{x.view.get('path', '')}"]
    runs = [i for i, x in enumerate(done) if x.name in ("run_tests", "final_check") and x.view.get("kind") == "run"]
    if "run" not in said and has_screens and code and (not runs or runs[-1] < code[-1]):
        return "run", "You changed code after the last run, so nobody knows whether it works. Run the tests of these screens now. If that is not possible, tell the person that it was not run."
    if "error" not in said and runs and done[runs[-1]].view.get("result") == "ERROR":
        return "error", "The last run ended with ERROR: nothing was compared. Repair it when a test or a setting is the cause. When the code of the app is the cause, call hand_over and tell the person plainly that it does not run and why."
    if auto and "final" not in said and runs and done[runs[-1]].name == "run_tests" and done[runs[-1]].view.get("result") == "PASS":
        return "final", "Every screen of the last run passes. Do final_check now: the person waits for that report."
    todo = done[runs[-1]].view.get("missing") if runs else None
    if "missing" not in said and todo and (todo["tests"] or todo["cases"]) and (code or any(x.name in ("take_screens", "ask_review") for x in done)):
        what = [*("the test of " + x["screen"] + "/" + x["id"] for x in todo["tests"]), *("the behaviour cases of " + n for n in todo["cases"])]
        return "missing", f"Not written yet: {', '.join(what)}. Write what belongs to the wish of the person and is approved, then run again. Name the rest in your last message, with the reason."
    if "hand" not in said and runs and done[runs[-1]].view.get("result") == "FAIL" and not any(x.name == "hand_over" for x in done[runs[-1]:]):
        return "hand", "The last run does not pass. You do not write the UI: call hand_over now, so that the person gets the list for the agent that does."
    if runs and any(x.name == "hand_over" and x.view.get("found") for x in done[runs[-1]:]):
        return None  # the rest of the plan waits for the person, who has the UI corrected first
    left = [x["text"] for x in plan if x["state"] != "done"]
    if "plan" not in said and left and any(x.name == "plan" for x in done):
        return "plan", f"These steps of your plan are not done: {'; '.join(left)}. Go on with them. If they are done or cannot be done, correct the plan and tell the person."
    return None


# ---- What the model reads ---------------------------------------------------------------------------------------

class History:
    """Keeps the conversation inside the room of the model. Shortened in large steps, not a little at every call,
    because a beginning that stays the same is cheap and fast for most services.

    `marks`: {"short": id, "drop": id}. Results older than `short` are cut, steps older than `drop` are left out.
    What the person wrote always stays."""

    def __init__(self, items: list[ChatItem], room: int, marks: dict):
        self.items, self.room, self.marks = items, room, dict(marks)
        self.most = max(1500, room // 4)  # of one result
        if self.size() > room:
            self.shorten(room * 6 // 10)

    def text(self, x: ChatItem) -> str:
        if x.role == "tool" and x.id < self.marks.get("short", 0) and len(x.text) > 300:
            return x.text[:120] + "… (old result, call again when you need it)"
        return x.text if len(x.text) <= self.most else x.text[:self.most] + "\n… (cut, ask for a smaller part)"

    def calls(self, x: ChatItem) -> list[dict]:
        calls = x.args.get("calls", []) if x.role == "assistant" else []
        most = self.most if x.id >= self.marks.get("short", 0) else 400
        return [{**c, "args": {k: v if len(str(v)) <= most else f"({len(str(v))} characters)" for k, v in c["args"].items()}} for c in calls]

    def dropped(self, x: ChatItem) -> bool:
        return x.role != "user" and x.id < self.marks.get("drop", 0)

    def size(self) -> int:
        return sum(len(self.text(x)) + len(json.dumps(self.calls(x), ensure_ascii=False)) for x in self.items if not self.dropped(x))

    def shorten(self, goal: int) -> None:
        starts = [x.id for x in self.items if x.role != "tool"][1:]  # an answer and the results of its calls stay together
        for mark in ("short", "drop"):
            for i in starts:
                if i > self.marks.get(mark, 0):
                    self.marks[mark] = i
                    if self.size() <= goal:
                        return


def about_context(error: Exception) -> bool:
    """The service refused the request because it was too long."""
    return getattr(error, "status", None) in (400, 413, 422, 500) and any(w in str(error).lower() for w in CONTEXT)


# ---- Undo ---------------------------------------------------------------------------------------------------

def mark_of(file: Path) -> str:
    return hashlib.sha256(file.read_bytes()).hexdigest()[:16] if file.is_file() else ""


class Undo:
    """The files as they were before the agent touched them after one message of the person."""

    def __init__(self, folder: Path):
        self.folder, self.index = folder, folder / "files.json"

    def rows(self) -> dict:
        return json.loads(self.index.read_text(encoding="utf-8")) if self.index.is_file() else {}

    def changed(self) -> dict:
        return {k: v for k, v in self.rows().items() if v["was"] != v["after"]}

    def before(self, file: Path) -> None:
        rows = self.rows()
        if str(file) in rows:
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        copy = f"{len(rows)}.old" if file.is_file() else ""
        if copy:
            (self.folder / copy).write_bytes(file.read_bytes())
        self.save(rows | {str(file): {"copy": copy, "was": mark_of(file), "after": mark_of(file)}})

    def after(self, file: Path) -> None:
        rows = self.rows()
        rows[str(file)]["after"] = mark_of(file)
        self.save(rows)

    def save(self, rows: dict) -> None:
        self.index.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")

    def run(self) -> tuple[list[str], list[str]]:
        """(put back, left alone because somebody changed them afterwards)"""
        back, left = [], []
        if not (rows := self.changed()):
            raise UserError("Không có gì để hoàn tác.")
        for name, row in rows.items():
            file = Path(name)
            if mark_of(file) != row["after"]:
                left.append(name)
                continue
            if row["copy"]:
                file.write_bytes((self.folder / row["copy"]).read_bytes())
            else:
                file.unlink(missing_ok=True)
            back.append(name)
        self.index.unlink()
        return back, left
