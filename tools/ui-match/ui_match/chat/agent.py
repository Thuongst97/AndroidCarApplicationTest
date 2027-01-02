"""Runs the chats: asks the model, does what it wants with the tools, and stops when only the person can go on."""
from __future__ import annotations

import json
import logging
import threading
import time
from contextvars import copy_context
from pathlib import Path

from sqlmodel import select

from ..i18n import current, language, t
from ..llm import LLMError, Message, Reply, ToolCall
from ..llm.base import parse_json_call
from ..llm import settings as llm_settings
from ..models import Chat, ChatItem, Project, Run, now
from ..services import design, figma, pipeline, review, runner, workflow
from ..services.repo import find_repo
from ..store import Store, UserError
from . import harness
from .guided import NOT_DONE, STOPPED, Guided
from .tools import Need, Result, Toolbox, app_folder

HERE = Path(__file__).resolve().parent
STEPS = 250  # for one message of the person
RESULT = 24_000  # characters of one result
PICTURES = 4  # that the model sees at once, the newest ones
log = logging.getLogger("ui_match.chat")


class Stopped(Exception):
    pass


class Chats:
    def __init__(self, store: Store, outside: dict, agents: dict | None = None, make_llm=None):
        """`agents`: project -> when an agent last waited for a review, for the page Test case."""
        self.store, self.outside, self.agents = store, outside, agents if agents is not None else {}
        self.make_llm = make_llm or (lambda: llm_settings.create(store))
        self._threads: dict[int, threading.Thread] = {}
        self._stop: set[int] = set()
        self._runs: dict[int, list[int]] = {}
        self._lock = threading.RLock()
        self._room = harness.ROOM  # smaller once the model said that a request was too long
        self._pictures = PICTURES  # so is this

    def recover(self) -> None:
        """After a restart of the web app: what was running is not running any more, what waits for the person still does."""
        with self.store.session() as s:
            for chat in s.exec(select(Chat).where(Chat.state == "working")).all():
                for item in s.exec(select(ChatItem).where(ChatItem.chat_id == chat.id, ChatItem.status == "running")).all():
                    self._change(s, chat, item, status="failed", text=STOPPED)
                chat.state = "stopped"
                s.add(chat)
            s.commit()
            waiting = [c.id for c in s.exec(select(Chat).where(Chat.state == "waiting"))]
        for chat_id in waiting:
            self._watch(chat_id)

    # ---- Rows -----------------------------------------------------------------------------------------------

    @staticmethod
    def _change(s, chat: Chat, item: ChatItem | None = None, **values) -> None:
        """Every change gets a number, so that an open page finds out what is new."""
        chat.rev += 1
        chat.updated = now()
        if item:
            for k, v in values.items():
                setattr(item, k, v)
            item.rev = chat.rev
            s.add(item)
        s.add(chat)

    def _add(self, chat_id: int, **values) -> int:
        with self._lock, self.store.session() as s:
            chat, item = s.get(Chat, chat_id), ChatItem(chat_id=chat_id, **values)
            self._change(s, chat, item)
            s.commit()
            return item.id

    def _update(self, item_id: int, **values) -> None:
        with self._lock, self.store.session() as s:
            item = s.get(ChatItem, item_id)
            self._change(s, s.get(Chat, item.chat_id), item, **values)
            s.commit()

    def _set(self, chat_id: int, **values) -> None:
        with self._lock, self.store.session() as s:
            chat = s.get(Chat, chat_id)
            for k, v in values.items():
                setattr(chat, k, v)
            self._change(s, chat)
            s.commit()

    def _items(self, chat_id: int) -> list[ChatItem]:
        with self.store.session() as s:
            return list(s.exec(select(ChatItem).where(ChatItem.chat_id == chat_id).order_by(ChatItem.id)))

    def _chat(self, chat_id: int) -> Chat:
        with self.store.session() as s:
            return s.get(Chat, chat_id)

    def pending(self, chat_id: int) -> ChatItem | None:
        return next((x for x in self._items(chat_id) if x.role == "tool" and x.status == "waiting"), None)

    # ---- What the person does -----------------------------------------------------------------------------------

    def send(self, chat_id: int, text: str) -> None:
        """A message. When the agent waits for something, the message can be the answer."""
        text = text.strip()
        if not text:
            raise UserError("Tin nhắn đang trống.")
        with self._lock:
            chat = self._chat(chat_id)
            if chat.state == "working":
                raise UserError("Trợ lý đang làm. Bấm Dừng trước, rồi nhắn tiếp.")
            self._free(chat)
            item, again = self.pending(chat_id), False
            if item:
                kind, options = item.view.get("need"), item.view.get("options", [])
                if kind == "app" and (folder := app_folder(text)):
                    self._set(chat_id, repo_dir=str(folder))
                    again = True
                elif kind == "module" and text in options:
                    self._set(chat_id, options={**chat.options, "module": text})
                    again = True
                elif kind == "answer":
                    self._update(item.id, status="done", text=f"The person answered: {text}", view={**item.view, "answer": text})
                    self.start(chat_id)
                    return
                else:
                    self._update(item.id, status="done", text=f"{NOT_DONE} The person wrote a message instead. Read it and go on from there.", view={"kind": "text", "text": ""})
            if not chat.title:
                self._set(chat_id, title=title_of(text))
            if not again:
                self._add(chat_id, role="user", text=text)
            self.start(chat_id)

    def go_on(self, chat_id: int) -> None:
        """The person did what the agent waited for, or wants a stopped chat to continue."""
        with self._lock:
            chat = self._chat(chat_id)
            if chat.state != "working":
                self._free(chat)
                self.start(chat_id)

    def _free(self, chat: Chat) -> None:
        """Two agents in one app would change the same files."""
        with self.store.session() as s:
            if chat.repo_dir and s.exec(select(Chat).where(Chat.state == "working", Chat.repo_dir == chat.repo_dir, Chat.id != chat.id)).first():
                raise UserError("Một trò chuyện khác đang làm việc với ứng dụng này. Chờ nó xong hoặc bấm Dừng ở đó.")

    def stop(self, chat_id: int) -> None:
        with self._lock:
            if self._chat(chat_id).state == "waiting":
                if item := self.pending(chat_id):
                    self._update(item.id, status="failed", text=STOPPED, view={"kind": "text", "text": ""})
                return self._set(chat_id, state="stopped")
        self._stop.add(chat_id)
        with self.store.session() as s:
            for i in self._runs.get(chat_id, []):
                if (run := s.get(Run, i)) and not run.finished:
                    run.cancel = True
                    s.add(run)
            s.commit()

    def delete(self, chat_id: int) -> None:
        with self._lock, self.store.session() as s:
            chat = s.get(Chat, chat_id)
            if chat.state == "working":
                raise UserError("Trợ lý đang làm. Bấm Dừng trước, rồi xóa.")
            for item in s.exec(select(ChatItem).where(ChatItem.chat_id == chat_id)).all():
                s.delete(item)
            s.flush()
            s.delete(chat)
            s.commit()

    # ---- The work ------------------------------------------------------------------------------------------------

    def start(self, chat_id: int) -> None:
        chosen = current.get()
        self._stop.discard(chat_id)
        self._set(chat_id, state="working")

        def work():
            current.set(chosen)  # the thread starts without the choice of the person
            state = "stopped"
            try:
                state = self._work(chat_id)
            except Stopped:
                self._add(chat_id, role="assistant", text="Đã dừng. Nhắn “tiếp tục” khi muốn trợ lý làm tiếp.", view={"kind": "stopped"})
            except harness.Stuck as e:
                self._add(chat_id, role="assistant", text=f"Trợ lý thử nhiều lần mà không đi tiếp được nên dừng lại: {e}\n\nNhắn cho trợ lý cách xử lý, hoặc để nó thử lại.", view={"kind": "stopped"})
            except LLMError as e:
                self._add(chat_id, role="assistant", text=f"LLM không trả lời được: {e}", view={"kind": "problem"})
            except Exception as e:  # the chat must say what happened, not just end
                log.exception("chat %s", chat_id)
                self._add(chat_id, role="assistant", text=f"UI Match gặp lỗi: {type(e).__name__}: {e}", view={"kind": "problem"})
            self._finish_calls(chat_id)
            self._set(chat_id, state=state)
            if state == "waiting":
                self._watch(chat_id)

        thread = threading.Thread(target=work, daemon=True)
        self._threads[chat_id] = thread
        thread.start()

    def wait(self, chat_id: int, seconds: float = 30) -> None:
        """For tests: until nothing works any more."""
        end = time.monotonic() + seconds
        while (thread := self._threads.get(chat_id)) and (thread.is_alive() or self._chat(chat_id).state == "working") and time.monotonic() < end:
            thread.join(0.05) if thread.ident else time.sleep(0.01)  # it is known a moment before it runs

    def _work(self, chat_id: int) -> str:
        llm = self.make_llm() or Guided(self._chat(chat_id).auto)
        try:
            return self._steps(chat_id, llm)
        finally:
            getattr(llm, "close", lambda: None)()

    def _steps(self, chat_id: int, llm) -> str:
        if item := self.pending(chat_id):
            if not self._do(chat_id, item.id, llm):
                return "waiting"
        for _ in range(STEPS):
            self._finish_calls(chat_id)
            self._check(chat_id)
            harness.check_stuck(harness.turn_of(self._items(chat_id)))
            reply = self._ask(chat_id, llm)
            if done := getattr(llm, "last_plan", None):
                self._set(chat_id, plan=done)
            if not self._take(chat_id, reply, llm):
                return "waiting"
            if not reply.tool_calls and not self._nudge(chat_id, reply, llm):
                return "idle"
        self._add(chat_id, role="assistant", text=f"Trợ lý đã làm {STEPS} bước nên dừng lại để bạn xem. Nhắn “tiếp tục” để làm tiếp.", view={"kind": "stopped"})
        return "idle"

    def _nudge(self, chat_id: int, reply: Reply, llm) -> bool:
        """The model wants to stop. True: something is open, so its words are kept from the page and it goes on."""
        if isinstance(llm, Guided):
            return False
        items, chat = self._items(chat_id), self._chat(chat_id)
        turn = harness.turn_of(items)
        if not reply.text.strip():
            found = ("empty", "Your answer was empty. Call a tool, or answer the person.")
        elif reply.cut:
            found = ("cut", "Your answer was cut off because it was too long. Say it shorter.")
        else:
            found = harness.unfinished(turn, chat.plan, self._project(chat) is not None, chat.auto)
        if not found or any(x.role == "note" and x.view.get("reason") == found[0] for x in turn):
            return False
        self._update(items[-1].id, view={"kind": "hidden"})
        self._add(chat_id, role="note", text=found[1], view={"kind": "hidden", "reason": found[0]})
        return True

    def _ask(self, chat_id: int, llm) -> Reply:
        """Asks again with less when the request was too long for the model."""
        while True:
            messages = self.messages(chat_id, llm)
            try:
                return self._answer(chat_id, llm, messages)
            except LLMError as e:
                size = sum(len(m.text) + sum(len(json.dumps(c.args, ensure_ascii=False)) for c in m.tool_calls) for m in messages[1:])
                seen = sum(len(m.images) for m in messages)
                if isinstance(llm, Guided) or not harness.about_context(e) or min(size, self._room) <= harness.SMALLEST and seen <= 1:
                    raise
                if seen > 1:
                    self._pictures = min(seen, self._pictures) // 2
                self._room = max(harness.SMALLEST, min(size, self._room) * 6 // 10)

    def _answer(self, chat_id: int, llm, messages: list[Message]) -> Reply:
        """A model can take minutes, and Stop must not wait for it."""
        found: list = []

        def ask():
            try:
                found.append(llm.chat(messages, Toolbox.specs(llm.supports_images)))
            except Exception as e:
                found.append(e)

        began = time.monotonic()
        thread = threading.Thread(target=copy_context().run, args=(ask,), daemon=True)
        thread.start()
        while thread.is_alive():
            thread.join(0.1)
            self._check(chat_id)
        self._check(chat_id)
        if isinstance(found[0], Exception):
            raise found[0]
        found[0].meta = {"seconds": round(time.monotonic() - began, 1), "read": found[0].input_tokens, "wrote": found[0].output_tokens}
        size, read = sum(len(m.text) for m in messages), found[0].input_tokens
        if size > 20_000 and 0 < read < size / 9 and not any(x.view.get("kind") == "warn" for x in self._items(chat_id)):
            self._add(chat_id, role="note", view={"kind": "warn", "read": read})  # some services cut the beginning without a word
        return found[0]

    def _check(self, chat_id: int) -> None:
        if chat_id in self._stop:
            raise Stopped

    def _finish_calls(self, chat_id: int) -> None:
        """Every call needs an answer, or the next request is refused: also those that a stop left behind."""
        for item in self._items(chat_id):
            if item.role == "tool" and item.status == "running":
                self._update(item.id, status="failed", text=STOPPED)

    def _take(self, chat_id: int, reply: Reply, llm) -> bool:
        """Saves the answer and does its calls. False: one of them waits for the person."""
        names = {x["name"] for x in Toolbox.specs()}
        if not reply.tool_calls and "{" in reply.text:  # some models write the call as text
            call, words = parse_json_call(reply.text)
            if call and call.name in names:
                reply.text, reply.tool_calls = words, [call]
        stamp = f"{chat_id}-{time.time_ns():x}"
        calls = [ToolCall(c.name, c.args, f"{stamp}-{i}") for i, c in enumerate(reply.tool_calls)]  # models repeat ids, or have none
        text = reply.text.rsplit("</think>", 1)[-1].strip()
        if not text and not calls and any(x.view.get("reason") == "empty" for x in harness.turn_of(self._items(chat_id))):
            text = t("LLM trả lời rỗng. Nhắn lại, hoặc thử một mô hình khác.")
        self._add(chat_id, role="assistant", text=text, args={"calls": [{"id": c.id, "name": c.name, "args": c.args} for c in calls]}, meta=getattr(reply, "meta", {}), **({"view": {"kind": "fixed"}} if isinstance(llm, Guided) else {}))
        rows = [self._add(chat_id, role="tool", name=c.name, call_id=c.id, args=c.args, status="running") for c in calls]
        for n, row in enumerate(rows):
            self._check(chat_id)
            if not isinstance(llm, Guided) and calls[n].name == "look_at" and sum(c.name == "look_at" for c in calls[:n]) >= self._pictures:
                self._update(row, status="done", view={"kind": "hidden"}, text=f"Not shown: you can look at {self._pictures} pictures at a time. Say what you see in these, then ask for the next ones.")
                continue
            if reply.cut and n == len(rows) - 1:
                self._update(row, status="failed", view={"kind": "problem"}, text=f"{NOT_DONE} Your answer was too long and was cut off, so this call is not complete. Write a long file in pieces: write_file for the first part, edit_file for the rest.")
                continue
            if not self._do(chat_id, row, llm):
                for rest in rows[n + 1:]:
                    self._update(rest, status="failed", text=f"{NOT_DONE} The call before it waits for the person. Call it again if it is still needed.")
                return False
        return True

    def _do(self, chat_id: int, item_id: int, llm) -> bool:
        with self.store.session() as s:
            chat, item = s.get(Chat, chat_id), s.get(ChatItem, item_id)
        items = self._items(chat_id)
        if not isinstance(llm, Guided) and item.status != "waiting" and (why := harness.refuse(item.name, item.args, harness.turn_of(items))):
            self._update(item_id, status="failed", text=harness.REFUSED + why, view={"kind": "hidden"})
            return True
        if not isinstance(llm, Guided) and item.name == "ask_review" and item.status != "waiting" and not any(x.name == "ask_review" and x.id != item_id for x in items) and self._no_cases(chat, item.args):
            self._update(item_id, status="failed", view={"kind": "hidden"}, text=harness.REFUSED + "these screens have no behaviour cases yet, so the person would approve pictures only. Write ui-match/behaviour/<screen id>.yaml first (guide behaviour-tests). "
                         "When there is nothing to press or to change on them, call ask_review again.")
            return True
        self._update(item_id, status="running", note="")
        said, began = [0.0, ""], time.monotonic()

        def say(text: str) -> None:
            if text != said[1] and time.monotonic() - said[0] > 0.3:
                said[:] = time.monotonic(), text
                self._update(item_id, note=str(text)[:300])

        self._runs[chat_id] = []
        box = Toolbox(self.store, chat, self.outside, say, self._runs[chat_id].extend, self._undo(chat_id, items), llm.supports_images)
        try:
            asked = {"screens": item.view["screens"]} if item.view.get("need") == "review" else {}  # also the ones that the person removed meanwhile
            result = box.call(item.name, {**item.args, **asked})
        except Need as need:
            self._keep(chat)
            self._update(item_id, status="waiting", note="", view={"kind": "need", "need": need.kind, **need.view})
            return False
        except figma.FigmaError as e:
            if "token" in e.title.lower():  # wrong, too old or without the right to read: the person puts in another one
                self._keep(chat)
                self._update(item_id, status="waiting", note="", view={"kind": "need", "need": "token", "problem": f"{e.title} {e.help_text}"})
                return False
            result = Result(" ".join(x for x in (t(e.title), t(e.help_text)) if x), {"kind": "problem"}, failed=True)
        except runner.EXPECTED as e:
            result = Result(t(str(e)), {"kind": "problem"}, failed=True)
        except Exception as e:  # often a value that the model made up: it can try again
            log.exception("tool %s", item.name)
            result = Result(f"{type(e).__name__}: {e}", {"kind": "problem"}, failed=True)
        self._keep(chat)
        self._check(chat_id)
        text = result.text if len(result.text) <= RESULT else result.text[:RESULT] + "\n… (cut, ask for a smaller part)"
        self._update(item_id, status="failed" if result.failed else "done", note="", text=text, view=result.view, images=result.images if llm.supports_images else [], meta={"seconds": round(time.monotonic() - began, 1)})
        return True

    def _no_cases(self, chat: Chat, args: dict) -> bool:
        root = find_repo(Path(chat.repo_dir)) if chat.repo_dir else None
        folder = root and root / "ui-match" / "behaviour"
        names = args.get("screens") if isinstance(args.get("screens"), list) else []
        return bool(root) and not any((folder / f"{n}.yaml").is_file() for n in names) and not (not names and any(folder.glob("*.yaml")))

    def _keep(self, chat: Chat) -> None:
        """What a tool changed in the chat itself."""
        self._set(chat.id, repo_dir=chat.repo_dir, link=chat.link, plan=chat.plan, options=chat.options)

    def set_auto(self, chat_id: int, on: bool) -> None:
        """Only a person does this, with the switch in the chat. A question or a review that waits goes on by itself then."""
        with self._lock:
            self._set(chat_id, auto=on)
            item = self.pending(chat_id)
            if on and self._chat(chat_id).state == "waiting" and item and item.view.get("need") in ("review", "answer"):
                self.go_on(chat_id)

    # ---- Undo ---------------------------------------------------------------------------------------------------------

    def _undo(self, chat_id: int, items: list[ChatItem] | None = None) -> harness.Undo:
        """One for each message of the person."""
        last = next((x.id for x in reversed(items if items is not None else self._items(chat_id)) if x.role == "user"), 0)
        return harness.Undo(self.store.dir / "chats" / str(chat_id) / str(last))

    def changed(self, chat_id: int) -> int:
        """How many files the agent changed after the last message."""
        return len(self._undo(chat_id).changed())

    def undo(self, chat_id: int) -> None:
        with self._lock:
            chat = self._chat(chat_id)
            if chat.state == "working":
                raise UserError("Trợ lý đang làm. Bấm Dừng trước, rồi hoàn tác.")
            self._free(chat)
            back, left = self._undo(chat_id).run()
            short = [Path(p).name for p in left]
            self._add(chat_id, role="note", text=f"The person undid your changes in: {', '.join(back) or 'nothing'}. Read a file again before you change it." + (f" Not undone, because somebody changed them later: {', '.join(left)}." if left else ""),
                      view={"kind": "undone", "files": len(back), "left": short})

    # ---- Waiting for a review --------------------------------------------------------------------------------------

    def _watch(self, chat_id: int) -> None:
        """The person can approve in the chat or on the page Test case: the work goes on either way."""
        item = self.pending(chat_id)
        if not item or item.view.get("need") != "review":
            return
        project_id, names = item.view["project"], item.view["screens"]

        try:  # now, or a quick decision within the first second would not show
            first = review._decisions(self.store, project_id)
        except (UserError, OSError, ValueError):
            first = "gone"

        def watch():
            before, looked = first, False
            while True:
                time.sleep(1)
                chat, waits = self._chat(chat_id), self.pending(chat_id)
                if not chat or chat.state != "waiting" or not waits or waits.id != item.id:
                    return
                self.agents[project_id] = time.monotonic()
                try:
                    seen = review._decisions(self.store, project_id)
                    if seen == before and looked:
                        continue
                    looked = True
                    done = review.look(self.store, project_id, names, review.APPROVAL)["done"]
                except (UserError, OSError, ValueError):
                    seen, done = "gone", True  # the tool says what is wrong
                if seen != before:
                    self._update(item.id)
                before = seen
                if done:
                    try:
                        self.go_on(chat_id)
                    except UserError:
                        looked = False  # another chat works in this app: again in a moment
                        continue
                    return

        threading.Thread(target=watch, daemon=True).start()

    # ---- What the model reads -----------------------------------------------------------------------------------------

    def messages(self, chat_id: int, llm) -> list[Message]:
        chat, items, found, seen = self._chat(chat_id), self._items(chat_id), [], []
        plain = isinstance(llm, Guided)  # it follows the results themselves
        history = harness.History(items, 10**9 if plain else self._room, chat.options.get("marks", {}))
        if not plain and history.marks != chat.options.get("marks", {}):
            self._set(chat_id, options={**chat.options, "marks": history.marks})
        if any(history.dropped(x) for x in items):
            found.append(Message("user", "[UI Match] Earlier steps are left out here to save room. The state at the end is up to date."))

        def show():  # after all results of one answer, because nothing may stand between them
            if seen:
                found.append(Message("user", "The pictures that you asked for, in this order.", list(seen)))
                seen.clear()

        for x in items:
            if history.dropped(x) or x.view.get("kind") == "warn":
                continue
            text = history.text(x)
            if x.role != "tool":
                show()
            if x.role == "assistant":
                calls = [ToolCall(c["name"], c["args"], c["id"]) for c in history.calls(x)]
                if text or calls:
                    found.append(Message("assistant", text, tool_calls=calls))
            elif x.role == "note":
                found.append(Message("user", f"[UI Match] {text}"))
            else:
                found.append(Message(x.role, text, tool_call_id=x.call_id))
                seen += map(Path, x.images)
        show()
        room = self._pictures
        for m in reversed(found):
            if m.images:
                m.images, more = [p.read_bytes() for p in m.images[-room:] if p.is_file()] if room > 0 else [], len(m.images)
                room -= len(m.images)
                if len(m.images) < more:
                    m.text = f"{more} pictures were here, and you see the last {len(m.images)} of them. Look again at one that you still need."
        if not plain and found:  # at the end: the beginning stays the same, which services keep ready
            found[-1].text += "\n\n" + self._state(chat, items, llm)
        return [Message("system", (HERE / "system.md").read_text(encoding="utf-8")), *found]

    def _project(self, chat: Chat) -> int | None:
        root = find_repo(Path(chat.repo_dir)) if chat.repo_dir else None
        with self.store.session() as s:
            project = root and s.exec(select(Project).where(Project.repo_dir == str(root))).first()
            return project.id if project and (root / "ui-match" / "screens.yaml").is_file() else None

    def _state(self, chat: Chat, items: list[ChatItem], llm) -> str:
        """What is true right now, so that the model does not have to remember it."""
        about = [f"App folder: {chat.repo_dir or 'not chosen yet'}", f"Figma link: {chat.link or 'none yet'}", f"You can {'see' if llm.supports_images else 'NOT see'} pictures."]
        tongue = "Vietnamese" if language() == "vi" else "English"
        about.append(f"The person chose {tongue}. Write everything that they read in {tongue} only, whatever language they or the design use: answers, plan, questions, options, "
                     "`action` and `expected` of the behaviour cases. Do not mix languages. Names from the design and the code stay as they are.")
        about.append("Mode: END TO END. The person allowed you to approve: ask_review does it at once, and nobody stops you before the report. So look at every picture first and drop_screens what is not exactly one screen. "
                     "Ask nothing. Write the tests and run. All PASS: final_check. Otherwise: hand_over. The person reads the report and presses Verify." if chat.auto else "Mode: the person approves the test cases in the chat.")
        try:
            if project_id := self._project(chat):
                with self.store.session() as s:
                    project = s.get(Project, project_id)
                    config = workflow.config_of(project)
                    rows = pipeline.status(self.store, s, project, config)
                    about.append(f"Design last read: {design.load(config)['link'] or 'unknown'}")
                about.append("Screens (state, next step): " + ("; ".join(f"{r['screen_id']}: {r['state']}, {r['next_step']}" for r in rows[:60]) or "none"))
        except (UserError, OSError, ValueError) as e:
            about.append(f"The files of UI Match have a problem: {e}")
        if chat.plan:
            about.append("Plan: " + "; ".join(f"[{x['state']}] {x['text']}" for x in chat.plan))
        if run := next((x for x in reversed(items) if x.role == "tool" and x.view.get("kind") == "run"), None):
            about.append(f"Last run: {run.view['result']}: " + "; ".join(f"{r['name']} {r['status']}" + (f" {r['percent']}%" if r.get("percent") else "") for r in run.view["rows"][:60]))
        if files := self._undo(chat.id, items).changed():
            about.append(f"Files you changed since the last message: {', '.join(Path(p).name for p in list(files)[:40])}")
        return "<state>\n" + "\n".join(about) + "\n</state>"

    def log(self, chat_id: int) -> str:
        """Every step as one line of JSON, to find out why an agent did something."""
        chat = self._chat(chat_id)
        rows = [{"chat": chat.title, "link": chat.link, "state": chat.state, "plan": chat.plan, "room": self._room, "marks": chat.options.get("marks", {})}]
        rows += [{"at": x.created.isoformat(), "role": x.role, "name": x.name, "status": x.status, "args": x.args, "text": x.text, **x.meta, **({"reason": x.view["reason"]} if x.view.get("reason") else {})} for x in self._items(chat_id)]
        return "\n".join(json.dumps({k: v for k, v in r.items() if v not in ("", {}, [])}, ensure_ascii=False) for r in rows) + "\n"


def title_of(text: str) -> str:
    """The words of the person, or the name of the design in the link."""
    from urllib.parse import unquote, urlparse
    words = " ".join(w for w in text.split() if not w.startswith("http"))
    if not words:
        parts = [p for p in urlparse(text.split()[0]).path.split("/") if p]
        words = unquote(parts[2]).replace("-", " ") if len(parts) > 2 else "Figma"
    return words[:70]
