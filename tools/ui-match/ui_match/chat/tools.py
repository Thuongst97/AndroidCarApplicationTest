"""What the chat can do. Each tool is a step of the command line, so the chat, the terminal and the web pages give the same results.

There is no tool that approves a test case, changes a threshold, a mask or a finding, or presses Verify: a person does that."""
from __future__ import annotations

import io
import json
import re
from collections import Counter
from pathlib import Path

from PIL import Image
from sqlmodel import select

from .. import cli
from ..i18n import t
from ..models import Chat, Project, Run, RunScreen, Screen
from ..services import cases, evidence, figma, handoff, pick, pipeline, review, runner, setup, start, token, workflow
from ..services.repo import SETTINGS, find_repo, load_config
from ..services.report import not_checked_count, run_screens, still
from ..store import Store, UserError, latest_capture, latest_design, screens_of
from .. import views
from . import files, harness

SKILLS = Path(__file__).resolve().parent.parent / "skills"
GUIDES = {"workflow": "figma-to-compose/SKILL.md", "find-screens": "figma-to-compose/references/find-screens.md", "behaviour-tests": "figma-to-compose/references/behaviour-tests.md",
          "screens-yaml": "figma-to-compose/references/screens-yaml.md", "sync-design": "figma-sync-design/SKILL.md", "export-assets": "figma-export-assets/SKILL.md"}
PAGE = 12_000  # characters of the frames in one result; notes and parts come on top, and a result that is too long would be cut
OLD = re.compile(r"(?i)\b(old|deprecated|draft|obsolete|archive|not used|unused|wip)\b|không dùng|bản cũ")


class Need(Exception):
    """Only the person can go on. The tool runs again when they did it. `kind`: token, app, module, review, answer."""

    def __init__(self, kind: str, **view):
        super().__init__(kind)
        self.kind, self.view = kind, view


class Result:
    def __init__(self, data, view: dict | None = None, images: list[str] = (), failed: bool = False):
        self.text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
        self.view, self.images, self.failed = view or {}, list(images), failed


def _tool(description: str, **properties):
    """`name=("type", "description")`; a name with `_` at its end is optional."""
    def schema(kind: str, text: str) -> dict:
        if kind == "list":
            return {"type": "array", "items": {"type": "string"}, "description": text}
        return {"type": kind, "description": text}

    def mark(f):
        f.spec = {"name": f.__name__, "description": description, "parameters": {
            "type": "object", "properties": {k.removesuffix("_"): v if isinstance(v, dict) else schema(*v) for k, v in properties.items()},
            "required": [k for k in properties if not k.endswith("_")]}}
        return f
    return mark


def app_folder(text: str) -> Path | None:
    """The root of the Android project that a person named."""
    text = text.strip().strip("\"'“”")
    if not text or len(text) > 500 or "\n" in text:
        return None
    try:
        folder = Path(text).expanduser()
        if not folder.is_absolute() or not folder.is_dir():
            return None
        return next((p for p in (folder, *folder.parents) if any((p / n).is_file() for n in SETTINGS)), None) or find_repo(folder)
    except OSError:
        return None


class Toolbox:
    """`outside`: what a test replaces, as in cli.main: figma, serials, execution. `say`: shows what happens right now."""

    def __init__(self, store: Store, chat: Chat, outside: dict, say=lambda text: None, started=lambda ids: None, undo=None, sees: bool = True):
        self.store, self.chat, self.say, self.undo = store, chat, say, undo
        self.sees = sees
        self.outside = {**outside, "started": started}

    # ---- Used by the tools -------------------------------------------------------------------------------

    @classmethod
    def specs(cls, images: bool = True) -> list[dict]:
        """A model that cannot see gets no tool for pictures: it would only lose time."""
        return [f.spec for n, f in vars(cls).items() if hasattr(f, "spec") and (images or n != "look_at")]

    def call(self, name: str, args: dict) -> Result:
        f = getattr(type(self), name, None)
        if not hasattr(f, "spec"):
            raise UserError(f"Không có công cụ “{name}”. Chỉ có: {', '.join(x['name'] for x in self.specs())}.")
        known, needed = f.spec["parameters"]["properties"], f.spec["parameters"]["required"]
        if missing := [k for k in needed if args.get(k) in (None, "")]:
            raise UserError(f"Công cụ {name} thiếu {', '.join(missing)}.")
        given = {}
        for k, v in args.items():
            if k not in known or v is None:
                continue
            kind = known[k]["type"]
            try:  # models mix these up
                if kind == "array" and isinstance(v, str):
                    v = json.loads(v) if v.strip().startswith("[") else [x.strip() for x in v.split(",") if x.strip()]
                given[k] = int(v) if kind == "integer" else v in (True, "true", "True", 1) if kind == "boolean" else str(v) if kind == "string" else v
            except ValueError:
                raise UserError(f"Công cụ {name}: {k} không hợp lệ.") from None
        listener = cli.heard.set(self.say)
        try:
            return f(self, **given)
        except SystemExit:
            raise UserError(f"Công cụ {name} không chạy được với các giá trị này.") from None
        finally:
            cli.heard.reset(listener)

    @property
    def root(self) -> Path:
        if not self.chat.repo_dir or not Path(self.chat.repo_dir).is_dir():
            raise Need("app")
        return Path(self.chat.repo_dir)

    def figma(self):
        if not token.get(self.store):
            raise Need("token")
        return self.outside["figma"]()

    def command(self, name: str, positional: str = "", **options) -> tuple:
        """Runs a command of the terminal in the folder of this app."""
        a = cli.parser().parse_args([name, *([positional] if positional else [])])
        for k, v in {**options, "folder": self.root, "store": self.store}.items():
            setattr(a, k, v)
        tools = {**self.outside, "figma": lambda value: self.outside["figma"]()}
        if name in cli.SETUP:
            return cli.SETUP[name](a, tools)
        with self.store.session() as s:
            if not find_repo(self.root):
                raise UserError("Ứng dụng này chưa có màn hình nào trong UI Match. Gửi liên kết Figma trước.")
            project = workflow.open_repo(self.store, s, find_repo(self.root))
            s.commit()
            return cli.DO[name](a, self.store, s, project, tools)

    def project(self, s) -> Project:
        root = find_repo(self.root)
        if not root:
            raise UserError("Ứng dụng này chưa có màn hình nào trong UI Match. Gửi liên kết Figma trước.")
        project = workflow.open_repo(self.store, s, root)
        s.commit()
        return project

    def link(self, link: str = "") -> str:
        found = link.strip() or self.chat.link
        if not found:
            raise UserError("Chưa có liên kết Figma. Dán liên kết vào khung trò chuyện.")
        figma.parse_link(found)
        self.chat.link = found
        return found

    def gallery(self, names: list[str]) -> dict:
        with self.store.session() as s:
            project = self.project(s)
            return {"kind": "screens", "project": project.id, "screens": [n for n in names]}

    def picture(self, path: Path) -> str:
        """Small enough for a model, and a copy: the file of a run can go away."""
        folder = self.store.dir / "chats"
        folder.mkdir(exist_ok=True)
        at = path.stat()
        out = folder / f"{path.stem}-{at.st_mtime_ns:x}-{at.st_size:x}.jpg"
        if not out.is_file():
            with Image.open(path) as im:
                im = im.convert("RGB")
                im.thumbnail((1600, 1600))
                im.save(out, "JPEG", quality=85)
        return str(out)

    # ---- Plan and questions --------------------------------------------------------------------------------

    @_tool("Show the person your plan and how far it is. Call it before you start to work and each time a step begins or ends. Always send all steps.",
           steps={"type": "array", "description": "3 to 8 short steps in the language of the person", "items": {
               "type": "object", "properties": {"text": {"type": "string"}, "state": {"type": "string", "enum": ["todo", "now", "done"]}}, "required": ["text", "state"]}})
    def plan(self, steps) -> Result:
        rows = [{"text": str(x.get("text", ""))[:200], "state": x.get("state") if x.get("state") in ("now", "done") else "todo"} for x in steps if isinstance(x, dict) and x.get("text")]
        if not rows:
            raise UserError("Kế hoạch phải có ít nhất một bước.")
        self.chat.plan = rows[:12]
        return Result("The person sees the plan. Go on with the work.", {"kind": "plan"})

    @_tool("Ask the person one question and wait for the answer. Only for a decision that you cannot make yourself.",
           question=("string", "One short question"), options_=("list", "Up to 4 short answers to choose from"))
    def ask_person(self, question: str, options=()) -> Result:
        if self.chat.auto:
            return Result("The person wants no questions before the report. Take the most likely answer yourself, go on, and name this assumption in your last message.", {"kind": "text", "text": question[:200]})
        raise Need("answer", question=question[:1000], options=[str(x)[:200] for x in options][:4])

    @_tool("Choose the folder of the Android app, when the person names another one than the current.", folder=("string", "Full path of the folder with settings.gradle"))
    def use_app(self, folder: str) -> Result:
        if not (found := app_folder(folder)):
            raise UserError(f"Không thấy ứng dụng Android (settings.gradle) trong “{folder}”.")
        self.chat.repo_dir = str(found)
        return Result({"app": str(found), "has_screens": bool(find_repo(found))}, {"kind": "text", "text": str(found)})

    # ---- Design ----------------------------------------------------------------------------------------------

    @_tool("First step for every Figma link. Reads the design and says which case it is. new: lists the frames that may be screens. known: the app has screens of this design already; "
           "says for each one whether the design changed, and lists new frames.",
           link=("string", "The Figma link as the person gave it"), size_=("string", "Size of the display, for example 1920x720, only when the found one is wrong"),
           page_=("integer", "A large design has several pages, and the result says how many. The first when left out"),
           fresh_=("boolean", "Read Figma again although it was read before. Costs calls of a small monthly limit"))
    def read_design(self, link: str, size: str = "", page: int = 1, fresh: bool = False) -> Result:
        link, root = self.link(link), self.root
        self.figma()
        if size:
            self.chat.options = {**self.chat.options, "size": size}
        repo = find_repo(root)
        if repo and load_config(repo).screens:
            report, _ = self.command("updates", link=link)
            rows = [{k: v for k, v in r.items() if k in ("screen_id", "status", "do", "maybe")} | ({"changes": r["changes"][:20]} if r.get("changes") else {}) for r in report["screens"]]
            changed = [r["screen_id"] for r in rows if r["status"] != "same"]
            new, where = part([short(f) for f in report["new"]], page)
            return Result({"case": "known", **where, "screens": rows, "new": new,
                           "next": "update_screens for what changed, take_screens for the new frames that are screens, nothing for `same`."},
                          {"kind": "design", "known": len(rows), "changed": len(changed), "new": len(report["new"])})
        seen, _, _ = self.command("pick", link, size=self.size(), fresh=fresh)
        found, where = part([short(f) for f in seen["screens"]], page)
        return Result({"case": "new", **where, "display": seen["display"], "sizes": seen["sizes"][:6], "screens": found, "beside": [short(f) for f in seen["beside"][:40]],
                       "parts": [short(f) for f in seen["parts"][:40]], "next": "Decide which frames are screens or popups, then take_screens once with all of them. Guide: find-screens."},
                      {"kind": "design", "screens": len(seen["screens"]), "beside": len(seen["beside"]), "parts": len(seen["parts"]), "display": seen["display"]})

    def size(self) -> str | None:
        return self.chat.options.get("size")

    @_tool("Search the names, titles and texts of the design that was read. Costs no Figma call.", text=("string", "Words to look for"))
    def find_frames(self, text: str) -> Result:
        self.figma()
        found, _, _ = self.command("pick", self.link(), size=self.size(), find=[text])
        return Result({"frames": [short(f) for f in found["found"][0]["frames"]]}, {"kind": "text", "text": text})

    @_tool("Take frames of the design as screens. Saves the reference pictures and writes the test cases, the tags and the capture tests. Take all of them in one call.",
           screens={"type": "array", "description": "The frames to take", "items": {"type": "object", "properties": {
               "name": {"type": "string", "description": "Short English name, `Seat / Heating`: the part before the slash is the composable, the part after it the state"},
               "node": {"type": "string", "description": "node_id of the frame, or node@x,y,w,h=1920x720 for a part of it"}}, "required": ["name", "node"]}})
    def take_screens(self, screens) -> Result:
        self.figma()
        pairs = [(str(x.get("name", "")).strip(), str(x.get("node", "")).strip()) for x in screens if isinstance(x, dict)]
        if not pairs:
            raise UserError("Chưa chọn khung nào.")
        if not find_repo(self.root) and not self.chat.options.get("module") and len(modules := start._app_modules(self.root)) > 1:
            raise Need("module", options=modules[:8])
        done, _, _ = self.command("pick", self.link(), size=self.size(), take=[f"{n}={node}" for n, node in pairs], module=self.chat.options.get("module"))
        names = [x["screen_id"] for x in done["cases"]]
        self.chat.options = {**self.chat.options, "taken": sorted({*self.chat.options.get("taken", []), *names})}
        return Result({"taken": [{k: x[k] for k in ("screen_id", "figma_node", "test", "checked_elements")} for x in done["cases"]], "changed_files": done["changed_files"][:60], "todo": done["todo"],
                       "next": "Do what `todo` says. Look at each picture with look_at when you can see pictures, then export_assets, behaviour cases, ask_review."}, self.gallery(names))

    @_tool("Take the new design for screens that changed in Figma.", screens=("list", "Screen ids from read_design"))
    def update_screens(self, screens) -> Result:
        self.figma()
        done, _ = self.command("updates", link=self.link(), apply=list(screens))
        return Result({"updated": done["updated"], "next": "Look at what changed with changes_of, change the code, then run."}, self.gallery(done["updated"]))

    @_tool("Export the icons and pictures of the screens from Figma to ui-match/assets.", screens_=("list", "Screen ids, all when left out"))
    def export_assets(self, screens=()) -> Result:
        self.figma()
        done, _ = self.command("assets", screen=list(screens))
        rows = [{"name": x["name"], "state": x["state"], "files": x["files"], "put_in": x["put_in"], "used_in": sorted({u["screen_id"] for u in x["used_in"]})} for x in done["assets"]]
        return Result({"folder": done["folder"], "assets": rows[:120]}, {"kind": "count", "count": len(rows), "what": "assets"})

    @_tool("What the designer changed in a screen since a person verified it.", screen=("string", "Screen id"))
    def changes_of(self, screen: str) -> Result:
        done, _ = self.command("changes", screen=screen)
        return Result({"changes": done["changes"][:80]}, {"kind": "count", "count": len(done["changes"]), "what": "changes"})

    @_tool("Look at pictures. `design`: the reference picture of a screen. `app`: how the app looked in the last run. `frame`: a frame of the Figma design by its node_id; costs one Figma call.",
           what={"type": "string", "enum": ["design", "app", "frame"], "description": "Which kind of picture"}, id=("string", "Screen id, or node_id for a frame"))
    def look_at(self, what: str, id: str) -> Result:
        if what == "frame":
            self.figma()
            done, _, _ = self.command("pick", self.link(), size=self.size(), picture=id.replace("-", ":"))
            path = self.picture(Path(done["image"]))
            return Result({"frame": id}, {"kind": "text", "text": id}, [path])
        with self.store.session() as s:
            project = self.project(s)
            screen = self.screen(s, project, id)
            if what == "design":
                row = latest_design(s, screen.id)
                path = row and self.store.design_file(row.id)
            else:
                row = latest_capture(s, screen.id)
                path = row and self.store.capture_file(row.id)
            if not row or not path.is_file():
                raise UserError(f"{id} chưa có ảnh này.")
            if what == "design":
                self.chat.options = {**self.chat.options, "looked": sorted({*self.chat.options.get("looked", []), f"{id}:{row.id}"})}
            return Result({"screen": id, "picture": what}, {"kind": "text", "text": id}, [self.picture(path)])

    @_tool("End-to-end mode only: throw away screens that you took by mistake, before they are approved. For example a cover, a table, an old version, or two screens in one picture.",
           screens=("list", "Screen ids"), why=("string", "One short reason"))
    def drop_screens(self, screens, why: str) -> Result:
        if not self.chat.auto:
            raise UserError("Chỉ người dùng được bỏ màn hình. Gọi ask_review để người dùng chọn.")
        with self.store.session() as s:
            project = self.project(s)
            rows = [self.screen(s, project, n) for n in dict.fromkeys(screens)]
            if wrong := [x.name for x in rows if x.name not in self.chat.options.get("taken", []) or f"cases:{x.name}" in project.approved]:
                raise UserError(f"Không được bỏ {', '.join(wrong)}: đã duyệt, hoặc không phải do trò chuyện này lấy.")
            if len(rows) >= len(screens_of(s, project.id)):
                raise UserError(pick.LAST)
            for x in rows:
                pick.drop(self.store, s, project, x)
            s.commit()
        return Result({"dropped": [x.name for x in rows]}, {"kind": "text", "text": f"{', '.join(x.name for x in rows)}. {why[:200]}"})

    def screen(self, s, project: Project, name: str) -> Screen:
        found = next((x for x in screens_of(s, project.id) if x.name == name), None)
        if not found:
            raise UserError(f"Không có màn hình “{name}” trong dự án này.")
        return found

    # ---- Review, state and runs --------------------------------------------------------------------------------

    @_tool("Show the person the pictures and test cases, and wait until they approved, rejected or removed every screen. No code for a screen before that. "
           "Write the behaviour cases first (guide: behaviour-tests).", screens_=("list", "Screen ids, all that wait when left out"))
    def ask_review(self, screens=()) -> Result:
        with self.store.session() as s:
            project = self.project(s)
            config = workflow.config_of(project)
            names = [n for n in screens] or [x.id for x in config.screens]
            pid = project.id
            unseen = [x.name for x in screens_of(s, pid) if x.name in names and (d := latest_design(s, x.id)) and f"{x.name}:{d.id}" not in self.chat.options.get("looked", [])]
        found, agent = review.look(self.store, pid, names, review.APPROVAL), []
        if self.chat.auto and not found["done"]:
            if self.sees and (left := [n for n in unseen if n in found["waiting"]]):
                raise UserError(f"Chưa xem ảnh của {', '.join(left[:20])}. Gọi look_at với `design` cho từng ảnh: phải là đúng một màn hình. Sai thì drop_screens rồi lấy lại đúng node.")
            agent = review.approve_by_agent(self.store, pid, names, not self.sees)
            found = review.look(self.store, pid, names, review.APPROVAL)
        if not found["done"]:
            raise Need("review", project=pid, screens=names)
        return Result({**{k: found[k] for k in ("ready", "edit", "removed")},
                       "next": "Approved screens: write the tests, not the UI. `edit`: change what the notes say, then ask_review again. `removed`: do not take them again."},
                      {"kind": "review", "project": pid, "screens": names, "done": True, "agent": len(agent)})

    @_tool("State and next step of every screen.", screens_=("list", "Screen ids, all when left out"))
    def status(self, screens=()) -> Result:
        done, _ = self.command("status", screen=list(screens))
        return Result({"screens": done["screens"]}, {"kind": "count", "count": len(done["screens"]), "what": "screens"})

    @_tool("Write the tags and capture tests again, after a change in ui-match/screens.yaml. A screen whose composable does not exist gets an empty one, so that the tests compile.")
    def regenerate(self) -> Result:
        done, _ = self.command("gen")
        config = load_config(find_repo(self.root))
        start.add_empty_screens(config, [x.id for x in config.screens])
        return Result({"changed_files": done["changed_files"]}, {"kind": "count", "count": len(done["changed_files"]), "what": "files"})

    @_tool("Run the tests of the screens and compare them with Figma. Draws them on this computer, no device needed. FAIL with `presence` findings is right while a screen has no UI.",
           screens_=("list", "Screen ids, all when left out"), fix_round_=("integer", "1 to 3, when you repaired a test after a FAIL. The number of runs of a screen is limited"),
           on_device_=("boolean", "Only when the screen cannot be drawn without a device"))
    def run_tests(self, screens=(), fix_round: int = 0, on_device: bool = False) -> Result:
        return self.run("run", screen=list(screens), fix_round=min(3, max(0, fix_round)), on_device=on_device)

    @_tool("Show the person what the app does not have yet or what differs from Figma, ready to copy for the agent that writes the UI. Call it after the last run when a screen has no UI or does not pass.")
    def hand_over(self) -> Result:
        with self.store.session() as s:
            project = self.project(s)
            found = handoff.now(self.store, s, project, workflow.config_of(project))
        return Result({"screens": [{"screen_id": r["screen"], "no_ui": r["new"], "absent": len(r["absent"]), "different": len(r["wrong"]), "failed_tests": len(r["tests"])} for r in found],
                       "next": "The person sees the list with a button to copy it. Say in one or two sentences what is missing, and that they send “run the tests” when the UI is written. Do not repeat the list." if found
                       else "The app has everything that was compared."}, {"kind": "handoff", "found": found})

    @_tool("Last check when run_tests says PASS: a clean build, the built screens again, and proof that nothing generated or approved was changed. Makes the report in which the person presses Verify.",
           on_device_=("boolean", "On the connected device, only when the person asks for it. Otherwise it is drawn on this computer"))
    def final_check(self, on_device: bool = False) -> Result:
        rows = self.command("status", screen=[])[0]["screens"]
        built = [r["screen_id"] for r in rows if r["state"] != "NEW"]
        if not built:
            raise UserError("Chưa có màn hình nào được viết trong ứng dụng.")
        return self.run("verify", screen=built, robolectric=not on_device)

    def run(self, command: str, **options) -> Result:
        ids: list[int] = []
        before = self.outside["started"]
        self.outside["started"] = lambda found: (ids.extend(found), before(found))
        try:
            data, _, code = self.command(command, **options)
        finally:
            self.outside["started"] = before
        rows, page = [], ""
        with self.store.session() as s:
            for run in (s.get(Run, i) for i in ids):
                for x in run_screens(s, run.id):
                    score = views.score(x.kind, x.passed, x.total, not_checked_count(x)) if x.kind else {}
                    rows.append({"name": x.name, "status": x.status, "percent": score.get("percent"), "error": x.error, "url": f"/runs/{run.id}/screens/{x.id}" if x.status in ("PASS", "FAIL") else f"/runs/{run.id}"})
                page = f"/batches/{ids[0]}" if len(ids) > 1 else f"/runs/{ids[0]}/report"
                violations, todo = list(run.violations), still(run)
        said = {"result": data["result"], "screens": [], "violations": violations, **({"not_written_yet": todo} if todo else {})}
        for run in data.get("runs", [data]):
            for x in run.get("screens", []):
                error = next((r["error"] for r in rows if r["name"] == x["screen_id"] and r["error"]), None)
                said["screens"].append({"screen_id": x["screen_id"], "result": x["result"], "checks": x["checks"], "causes": x["causes"][:12], **({"error": t(error)} if error else {}),
                                        "findings": [{k: f[k] for k in ("element_id", "check", "severity", "expected", "actual")} for f in x["findings"] if f["status"] not in pipeline.SETTLED][:40]})
        if data["result"] == "ERROR":
            said["log"] = self.log_of(ids)
            said["next"] = "Repair it when a test or a setting is the cause. When the code of the app does not build, call hand_over."
        elif data["result"] == "FAIL":
            said["next"] = "Do not repair the UI. Write tests that are still missing, correct a test that is wrong, then call hand_over."
        return Result(said, {"kind": "run", "final": command == "verify", "result": data["result"], "rows": rows, "url": page, "violations": violations, **({"missing": todo, "ask": evidence.request(ids[0], todo)} if todo else {})}, failed=data["result"] == "ERROR")

    def log_of(self, ids: list[int]) -> str:
        from ..models import RunEvent
        with self.store.session() as s:
            lines = [e.message for i in ids for e in s.exec(select(RunEvent).where(RunEvent.run_id == i).order_by(RunEvent.id))]
        return "\n".join(t(x) for x in lines)[-6000:]

    # ---- Code ------------------------------------------------------------------------------------------------

    @_tool("List files of the app.", pattern_=("string", "Part of the path, `*` for anything, for example `ui/*Screen.kt`"))
    def list_files(self, pattern: str = "") -> Result:
        found = files.listing(self.root, pattern)
        return Result(found, {"kind": "text", "text": pattern or "*"})

    @_tool("Search in the files of the app.", text=("string", "A regular expression"), pattern_=("string", "Only in files whose path has this"))
    def search_code(self, text: str, pattern: str = "") -> Result:
        return Result(files.search(self.root, text, pattern), {"kind": "text", "text": text[:120]})

    @_tool("Read a file of the app.", path=("string", "Path from the folder of the app"), start_=("integer", "First line"), lines_=("integer", "How many lines, 400 when left out"))
    def read_file(self, path: str, start: int = 1, lines: int = 400) -> Result:
        found = files.read(self.root, path, start, min(lines, 1500))
        self.saw(files.place(self.root, path))
        return Result(found, {"kind": "text", "text": path})

    def saw(self, file: Path) -> None:
        rows = {**self.chat.options.get("seen", {}), str(file): harness.mark_of(file)}
        self.chat.options = {**self.chat.options, "seen": dict(list(rows.items())[-300:])}

    def change(self, path: str, new: str, do) -> Result:
        """Around every change of a file: nothing before the approval, nothing of a person is lost, and it can be undone."""
        file = files.place(self.root, path)
        if "/src/" in f"/{file.relative_to(self.root.resolve()).as_posix()}":
            self.approved(new)
        if self.undo:
            self.undo.before(file)
        try:
            done = do()
        finally:
            if self.undo:
                self.undo.after(file)
        self.saw(file)
        problem = self.problem_of(done["path"])
        return Result({**{k: done[k] for k in ("path", "added", "removed")}, **({"problem": problem, "next": "Correct this file now."} if problem else {})}, {"kind": "diff", **done})

    def approved(self, text: str) -> None:
        """No code for a screen whose test cases still wait for a person."""
        if not find_repo(self.root):
            return
        with self.store.session() as s:
            project = self.project(s)
            config = workflow.config_of(project)
            steps = {r["screen_id"]: r["next_step"] for r in pipeline.status(self.store, s, project, config)}
        waits = [x for x in config.screens if steps.get(x.id) in review.APPROVAL]
        found = [x.id for x in waits if len(waits) == len(steps) or re.search(rf"\b{re.escape(x.name)}\b", text)]
        if found:
            raise UserError(f"Chưa được viết mã cho {', '.join(found[:12])}: người dùng chưa duyệt ca kiểm thử. Gọi ask_review trước.")

    def problem_of(self, path: str) -> str:
        """A mistake in a file of UI Match shows at once, not in the next run."""
        try:
            if path == "ui-match/screens.yaml":
                load_config(find_repo(self.root))
            elif path.startswith("ui-match/behaviour/"):
                cases.behaviour(load_config(find_repo(self.root)), Path(path).stem)
        except (UserError, ValueError) as e:
            return t(str(e))
        return ""

    @_tool("Create a file, or replace all of it.", path=("string", "Path from the folder of the app"), text=("string", "The whole content"))
    def write_file(self, path: str, text: str) -> Result:
        file = files.place(self.root, path)
        files.protect(self.root, file, file.read_text(encoding="utf-8") if file.is_file() else None, text)
        if file.is_file() and self.chat.options.get("seen", {}).get(str(file)) != harness.mark_of(file):
            raise UserError(f"“{path}” đã có và khác với lần đọc trước, hoặc chưa được đọc. Đọc tệp trước rồi mới ghi đè, hoặc dùng edit_file.")
        return self.change(path, text, lambda: files.write(self.root, path, text))

    @_tool("Replace one piece of a file.", path=("string", "Path from the folder of the app"), old=("string", "The exact text, it must be there once"), new_=("string", "The text to put there"))
    def edit_file(self, path: str, old: str, new: str = "") -> Result:
        return self.change(path, new, lambda: files.edit(self.root, path, old, new))

    @_tool("Read how to do a part of the work well.", topic={"type": "string", "enum": list(GUIDES), "description": "Which part"})
    def guide(self, topic: str) -> Result:
        if topic not in GUIDES:
            raise UserError(f"Không có hướng dẫn “{topic}”.")
        return Result((SKILLS / GUIDES[topic]).read_text(encoding="utf-8"), {"kind": "text", "text": topic})

    @_tool("Check whether this computer has all it needs: Figma token, Java, devices.")
    def check_machine(self) -> Result:
        rows = [{**r, "detail": t(r["detail"])} for r in setup.doctor(self.root, self.outside["serials"], self.store)]
        return Result({"checks": rows}, {"kind": "text", "text": ""})


def part(rows: list[dict], page: int) -> tuple[list[dict], dict]:
    """One page of a long list, and what the model has to know about the others. Frames that were not taken do not come back later."""
    pages, size = [[]], 0
    for x in rows:
        size += len(json.dumps(x, ensure_ascii=False))
        if size > PAGE and pages[-1]:
            pages.append([])
            size = len(json.dumps(x, ensure_ascii=False))
        pages[-1].append(x)
    if len(pages) == 1:
        return rows, {}
    page = min(max(page, 1), len(pages))
    return pages[page - 1], {"page": f"{page} of {len(pages)}, {len(rows)} frames in all. Read every page with read_design before you call take_screens: what you do not take then is not listed again."}


def short(f: dict) -> dict:
    """A frame for the model: only what helps to decide."""
    return {"node": f["node_id"], "name": f["name"], "size": f["size"], "texts": f["texts"][:6], **{k: f[k] for k in ("title", "path", "screen_id", "on_screen", "like") if f.get(k)}}
