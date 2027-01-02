"""The chat: from one link to test cases, an approval and a run, with and without a language model."""
import io
import json
import re
import urllib.error
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from helpers import FakeDevice, FakeFigma, capture, fake_process, layer, make_repo, png, without, words
from test_exported import new_app
from test_pick import LINK, sheet
from test_robolectric import Done, gradle

from ui_match import cli
from ui_match.chat import files, harness, text
from ui_match.chat.tools import Toolbox
from ui_match.llm import LLM, LLMError, Message, OpenAICompatibleLLM, Reply, ToolCall
from ui_match.llm import settings as llm_settings
from ui_match.main import create_app
from ui_match.services import codegen, repo, token
from ui_match.store import UserError


class Model(LLM):
    """Says what a test wrote down: a text, or (tool, args) for each step. A function gets the messages."""
    supports_images = True

    def __init__(self, *steps):
        self.steps, self.seen = list(steps), []

    def chat(self, messages, tools):
        self.seen.append(messages)
        step = self.steps.pop(0) if self.steps else "done"
        step = step(messages) if callable(step) else step
        if isinstance(step, Exception):
            raise step
        if isinstance(step, Reply):
            return step
        if isinstance(step, str):
            return Reply(step)
        calls = step if isinstance(step, list) else [step]
        return Reply("", [ToolCall(n, a, "same id") for n, a in calls])


class Web(TestClient):
    def __init__(self, store, figma=None, model=None, device=None, process=None):
        self.figma, self.device, self.calls, self.store = figma or FakeFigma(), device or FakeDevice(), [], store
        self.app_ = create_app(store, list_serials=lambda: ["fake"], list_devices=lambda: [self.device.info()], device_factory=self.device, figma_client=self.figma.client,
                               jobs_options={"process": process or fake_process(self.calls)}, make_llm=(lambda: model) if model else None)
        super().__init__(self.app_, base_url="http://127.0.0.1:8000", headers={"accept": "application/json"})
        self.chats = self.app_.state.chats

    def say(self, words, repo_dir="", chat=None, **more):
        r = self.post(f"/chats/{chat}/messages", data={"text": words}) if chat else self.post("/chats", data={"text": words, "repo_dir": str(repo_dir), **more})
        assert r.status_code == 200, r.text
        chat = chat or r.json()["id"]
        self.chats.wait(chat)
        return chat

    def items(self, chat):
        return self.chats._items(chat)

    def look(self, chat, rev=-1):
        r = self.get(f"/chats/{chat}/updates?rev={rev}")
        assert r.status_code == 200, r.text
        return r.json()

    def html(self, chat):
        return "\n".join(x["html"] for x in self.look(chat)["items"] if "html" in x)

    def decide(self, chat, action, names=None, **more):
        """What the buttons of the review card send."""
        page = self.html(chat)
        need = self.chats.pending(chat).view
        data = {"screen": names or need["screens"], "action": action, "by": "An", **more}
        for n in data["screen"]:
            data[f"seen_{n}"] = page.partition(f'name="seen_{n}" value="')[2].partition('"')[0]
        r = self.post(f"/projects/{need['project']}/cases", data=data)
        assert r.status_code == 200, r.text
        import time
        for _ in range(80):
            if self.chats._chat(chat).state != "waiting":
                break
            time.sleep(0.05)
        self.chats.wait(chat)


@pytest.fixture
def new(store, tmp_path):
    token.save(store, "figd_x")
    return Web(store, FakeFigma({"5:0": sheet()})), new_app(tmp_path)


def test_a_link_becomes_test_cases_without_a_model(new):
    web, app = new
    chat = web.say(f"{LINK} làm cho anh", app)
    seen = web.look(chat)
    assert seen["state"] == "waiting" and seen["title"] == "làm cho anh"
    assert [x.id for x in repo.load_config(app).screens] == ["seat_heating", "seat_massage", "media", "popup"], "the version table is left out"
    page = web.html(chat)
    assert "Xem ảnh rồi duyệt" in page and page.count('name="screen"') == 4 and "Xem ảnh rồi duyệt" in page
    assert '<li class="done"><i></i>Lấy ảnh mẫu, tạo ca kiểm thử' in seen["plan"] and '<li class="now"><i></i>Bạn duyệt' in seen["plan"]
    web.decide(chat, "deleted", ["popup"])
    assert web.look(chat)["state"] == "waiting" and web.html(chat).count('name="screen"') == 3
    web.decide(chat, "approved", ["seat_heating", "seat_massage", "media"])
    seen = web.look(chat)
    assert seen["state"] == "idle"
    assert "3 đã duyệt, 0 cần sửa, 1 đã bỏ" in web.html(chat) and "Sao chép cho trợ lý lập trình" in web.items(chat)[-1].text
    listed = results(web, chat, "hand_over")[-1].view["found"]
    assert [r["screen"] for r in listed] == ["seat_heating", "seat_massage", "media"] and all(r["new"] for r in listed)
    assert "data-copy" in web.html(chat) and listed[0]["file"].endswith("Screen.kt") and listed[0]["file"] in web.html(chat)
    before = len(web.figma.requests)
    web.say(LINK, chat=chat)
    assert "ask_review" in [x.name for x in web.items(chat)[-8:]] and "3 màn hình đã có, 0 thay đổi" in web.html(chat)
    assert [x.id for x in repo.load_config(app).screens] == ["seat_heating", "seat_massage", "media"], "what the person removed does not come back"
    assert len(web.figma.requests) - before <= 4
    web.say("chạy kiểm thử", chat=chat)
    assert "Sao chép cho" in web.items(chat)[-1].text and web.look(chat, web.look(chat)["rev"])["items"] == []


def test_screens_that_the_app_has_are_run(store, tmp_path):
    token.save(store, "figd_x")
    drawn = {}
    web, app = Web(store, process=lambda argv, **kw: gradle([], **drawn)(argv, **kw)), make_repo(tmp_path / "repo")
    chat = web.say("https://www.figma.com/design/FILE/x", app)
    web.chats.wait(chat)
    assert web.look(chat)["state"] == "waiting", web.items(chat)[-1]
    web.decide(chat, "approved")
    page = web.html(chat)
    assert "Đã chạy 1 màn hình: 1 đạt" in web.items(chat)[-1].text, web.items(chat)[-1].text
    assert "Mở báo cáo" in page and '/run-screens/1/device.png' in page and "Climate" not in web.look(chat)["plan"]
    assert web.look(chat)["plan"].count('<li class="done') == 9, "nothing can be verified before the last check"
    for url in ("/", f"/chats/{chat}", "/projects", "/runs/1/report", "/?repo=" + str(app)):
        assert web.get(url).status_code == 200, url
    drawn["layers"] = without("btn_temp_up")
    web.say("chạy kiểm thử lại", chat=chat)
    assert "1 chưa đạt" in web.items(chat)[-1].text


def test_it_asks_for_the_app_and_the_token_and_goes_on(store, tmp_path):
    web, app = Web(store, FakeFigma({"5:0": sheet()})), new_app(tmp_path)
    chat = web.say(LINK)
    assert "Ứng dụng nằm ở thư mục nào?" in web.html(chat)
    assert web.post(f"/chats/{chat}/app", data={"repo_dir": str(tmp_path / "nothing")}).status_code == 400
    web.say(str(app), chat=chat)  # typed as a message
    assert "Cần token Figma" in web.html(chat) and web.look(chat)["folder"] == str(app)
    assert web.post(f"/chats/{chat}/token", data={"token": " "}).status_code == 400
    web.figma.failure = httpx.Response(403, json={"err": "Invalid token"})
    web.post(f"/chats/{chat}/token", data={"token": "figd_wrong"})
    web.chats.wait(chat)
    assert "Sai token Figma" in web.html(chat)
    web.figma.failure = None
    web.post(f"/chats/{chat}/token", data={"token": "figd_right"})
    web.chats.wait(chat)
    page = web.html(chat)
    assert "Xem ảnh rồi duyệt" in page and "figd_" not in page.replace("figd_…", "")
    assert not any("figd_" in x.text + json.dumps(x.args) + json.dumps(x.view) for x in web.items(chat))


def test_several_modules_and_free_words(store, tmp_path):
    token.save(store, "figd_x")
    web, app = Web(store, FakeFigma({"5:0": sheet()})), new_app(tmp_path)
    other = app / "other"
    other.mkdir()
    (other / "build.gradle").write_text('android {\n applicationId "com.example.other"\n}\n')
    chat = web.say(LINK, app)
    assert "dùng mô-đun nào?" in web.html(chat) and 'data-say=":other"' in web.html(chat)
    web.say(":app", chat=chat)
    assert "Xem ảnh rồi duyệt" in web.html(chat)
    web.say("em khỏe không", chat=chat)
    assert "Kết nối LLM" in web.items(chat)[-1].text and web.look(chat)["state"] == "idle"
    web.say("tiếp tục", chat=chat)
    assert "Xem ảnh rồi duyệt" in web.html(chat)
    web.post(f"/chats/{chat}/stop")
    assert web.look(chat)["state"] == "stopped"


def test_a_model_does_the_work_and_only_a_person_approves(store, tmp_path):
    token.save(store, "figd_x")
    app = new_app(tmp_path)
    behaviour = "- id: level\n  action: Chạm mức 3\n  expected: Sáng 3 vạch\n  source: assumed\n"
    kt = "app/src/androidTest/java"
    model = Model([("plan", {"steps": [{"text": "Đọc bản thiết kế", "state": "now"}]}), ("read_design", {"link": LINK})],
                  ("take_screens", {"screens": [{"name": "Seat / Heating", "node": "6:1"}]}),
                  [("look_at", {"what": "design", "id": "seat_heating"}), ("guide", {"topic": "behaviour-tests"})],
                  ("write_file", {"path": "ui-match/behaviour/seat_heating.yaml", "text": behaviour}),
                  [("ask_review", {}), ("status", {})],
                  ("write_file", {"path": f"{kt}/com/example/x/New.kt", "text": "package x\nfun a() {}\n"}),
                  ("edit_file", {"path": f"{kt}/com/example/x/New.kt", "old": "fun a() {}", "new": "fun a() {\n}"}),
                  ("read_file", {"path": f"{kt}/com/example/x/New.kt"}), ("search_code", {"text": r"fun a\(", "pattern": "New"}),
                  ("write_file", {"path": "ui-match/approvals.json", "text": "{}"}), ("nothing", {}), ("take_screens", {}),
                  *["Xong **1** màn hình."] * 3)
    web = Web(store, FakeFigma({"5:0": sheet()}), model)
    chat = web.say(LINK, app)
    assert web.look(chat)["state"] == "waiting" and "1 ca kiểm thử hành vi" in web.html(chat) and "trợ lý tự đoán" in web.html(chat)
    pictures = [m for m in model.seen[3] if m.images]
    assert len(pictures) == 1 and pictures[0].images[0][:2] == b"\xff\xd8" and model.seen[3][-1] is pictures[0], "after all results"
    web.decide(chat, "approved")
    results = {x.name: x for x in web.items(chat) if x.role == "tool"}
    assert "do UI Match quản lý" in next(x.text for x in web.items(chat) if x.name == "write_file" and x.status == "failed")
    assert results["nothing"].status == "failed" and "thiếu screens" in results["take_screens"].text
    assert json.loads(results["ask_review"].text)["ready"][0]["screen_id"] == "seat_heating"
    assert "New.kt:2" in results["search_code"].text and "fun a() {\n}" in json.loads(results["read_file"].text)["text"]
    page = web.html(chat)
    assert "Xong <b>1</b> màn hình." in page and '<span class="add">+fun a() {' in page
    for messages in model.seen:  # every call has its answer, or a service refuses the request
        calls = [c.id for m in messages for c in m.tool_calls]
        assert len(set(calls)) == len(calls) and calls == [m.tool_call_id for m in messages if m.role == "tool"]
    assert not {"approve", "verify", "threshold", "finding"} & {w for s in Toolbox.specs() for w in s["name"].split("_")}


def test_notes_go_back_to_the_model_and_questions_wait(store, tmp_path):
    token.save(store, "figd_x")
    model = Model(("read_design", {"link": LINK}), ("take_screens", {"screens": json.dumps([]) or []}), ("take_screens", {"screens": [{"name": "Seat", "node": "6:1"}]}), ("ask_review", {"screens": "seat"}), ("ask_review", {"screens": "seat"}),
                  ("ask_person", {"question": "Màu nào?", "options": ["Đỏ", "Xanh"]}), "ok")
    web = Web(store, FakeFigma({"5:0": sheet()}), model)
    chat = web.say(LINK, new_app(tmp_path))
    web.decide(chat, "noted", note="lấy nhầm bản cũ")
    asked = results(web, chat, "ask_review")
    assert "no behaviour cases yet" in asked[0].text and "lấy nhầm bản cũ" in asked[1].text
    assert web.look(chat)["state"] == "waiting" and 'data-say="Xanh"' in web.html(chat)
    web.say("Xanh", chat=chat)
    assert "The person answered: Xanh" in model.seen[-1][-1].text and web.look(chat)["state"] == "idle"


def test_stop_problems_and_a_restart(store, tmp_path):
    app = make_repo(tmp_path / "repo")
    model = Model(LLMError("Cannot reach the gateway"), ValueError("odd"), lambda m: (web.chats.stop(1), "x")[1], ("run_tests", {}), "fertig")
    web = Web(store, model=model)
    chat = web.say("hi", app)
    assert "LLM không trả lời được: Cannot reach the gateway" in web.html(chat) and web.look(chat)["state"] == "stopped"
    web.say("again", chat=chat)
    assert "ValueError: odd" in web.html(chat)
    web.say("again", chat=chat)
    assert "Làm tiếp" in web.html(chat) and web.look(chat)["state"] == "stopped"
    with store.session() as s:
        from ui_match.models import Chat, ChatItem
        s.add(ChatItem(chat_id=chat, role="tool", name="run_tests", status="running", rev=99))
        c = s.get(Chat, chat)
        c.state = "working"
        s.add(c)
        s.commit()
    assert web.post(f"/chats/{chat}/messages", data={"text": "x"}).status_code == 400
    assert web.post(f"/chats/{chat}/delete").status_code == 400
    assert web.post("/chats", data={"text": "x", "repo_dir": str(app)}).status_code == 400, "one agent for one app"
    web = Web(store, model=model)
    assert web.look(chat)["state"] == "stopped" and web.items(chat)[-1].status == "failed"
    assert web.post(f"/chats/{chat}/delete").json() == {"url": "/"} and web.get(f"/chats/{chat}/updates").status_code == 404


def test_old_results_make_room(store):
    web = Web(store, model=Model())
    chat = web.say("hi")
    for i in range(20):
        web.chats._add(chat, role="assistant", args={"calls": [{"id": f"c{i}", "name": "guide", "args": {}}]})
        web.chats._add(chat, role="tool", call_id=f"c{i}", text="x" * 20_000)
    found = web.chats.messages(chat, Model())
    assert sum(len(m.text) for m in found[1:]) <= 165_000 and found[-1].text.startswith("x" * 20_000 + "\n\n<state>") and "old result" in found[4].text


# ---- The harness -------------------------------------------------------------------------------------------------

def built(store, tmp_path, *steps, **more):
    """An app that has one screen, and a model that says `steps`."""
    token.save(store, "figd_x")
    model = Model(*steps)
    return Web(store, model=model, **more), make_repo(tmp_path / "repo"), model


def results(web, chat, name):
    return [x for x in web.items(chat) if x.name == name]


def test_no_code_before_the_approval_and_nothing_of_a_person_is_lost(store, tmp_path):
    kt = "app/src/androidTest/java/com/example/x/New.kt"
    write = ("write_file", {"path": kt, "text": "fun a() {}\n"})
    token.save(store, "figd_x")
    app = new_app(tmp_path)

    def person(_):
        (app / kt).write_text("fun mine() {}\n")
        return ("write_file", {"path": kt, "text": "fun b() {}\n"})
    model = Model(("read_design", {"link": LINK}), ("take_screens", {"screens": [{"name": "Seat", "node": "6:1"}]}), write, ("ask_review", {}), ("ask_review", {}), write, person,
                  ("read_file", {"path": kt}), ("write_file", {"path": kt, "text": "fun mine() {}\nfun b() {}\n"}),
                  ("write_file", {"path": "ui-match/behaviour/seat.yaml", "text": "- id: off\n  action: a\n  expected: b\n  source: assumed\n"}), "x", "x")
    web = Web(store, FakeFigma({"5:0": sheet()}), model)
    chat = web.say(LINK, app)
    assert "chưa duyệt" in results(web, chat, "write_file")[0].text and not (app / kt).exists()
    web.decide(chat, "approved")
    rows = results(web, chat, "write_file")
    assert [x.status for x in rows] == ["failed", "done", "failed", "done", "done"] and "Đọc tệp trước" in rows[2].text
    assert "ngoặc kép" in rows[4].text and (app / kt).read_text() == "fun mine() {}\nfun b() {}\n"
    assert web.look(chat)["changed"] == 2


def test_only_the_screens_that_wait_are_locked(store, tmp_path):
    """One screen is approved and another waits: code that names the one that waits is refused, the rest is written."""
    kt = "app/src/androidTest/java/com/example/x/{}.kt".format
    web, app, model = built(store, tmp_path, ("write_file", {"path": kt("A"), "text": "fun a() = SeatScreen()\n"}), ("write_file", {"path": kt("B"), "text": "fun b() = ClimateScreen()\n"}), "x", "x")
    screens = app / "ui-match/screens.yaml"
    screens.write_text(screens.read_text().rstrip("\n") + '\n  - id: seat\n    figma_node: "1:2"\n    composable: com.example.climate.ui.SeatScreen\n')
    steps = {"climate_default": "run", "seat": "review_cases"}
    with patch("ui_match.chat.tools.pipeline.status", lambda *a: [{"screen_id": k, "state": "NEW", "missing_tags": [], "next_step": v} for k, v in steps.items()]):
        chat = web.say("go", app)
    rows = results(web, chat, "write_file")
    assert [x.status for x in rows] == ["failed", "done"] and "chưa duyệt" in rows[0].text and "seat" in rows[0].text
    assert not (app / kt("A")).exists() and (app / kt("B")).exists()


def test_a_run_before_the_approval_does_not_block_it(store, tmp_path):
    """The empty screen was captured first. The approval must hold all the same, or the chat waits for ever."""
    token.save(store, "figd_x")
    model = Model(("read_design", {"link": LINK.replace("5-0", "1-1")}), ("take_screens", {"screens": [{"name": "Climate", "node": "1:1"}]}), ("run_tests", {}), ("ask_review", {}), ("ask_review", {}), "x", "x", "x")

    def draws_nothing(argv, **kw):
        folder = Path(next(x for x in argv if x.startswith("-DuiMatch.folder=")).partition("=")[2])
        name = next(x for x in argv if x.endswith(".climate")).removesuffix(".climate")
        (folder / "results.txt").write_text(f"{name}#climate\tSUCCESS\t\n", encoding="utf-8")
        (folder / "captures/climate.png").write_bytes(png([]))
        (folder / "captures/climate.json").write_text(json.dumps(capture([], screen="climate")), encoding="utf-8")
        return Done(0, b"")
    web = Web(store, FakeFigma(), model, process=draws_nothing)
    chat = web.say(LINK.replace("5-0", "1-1"), new_app(tmp_path))
    assert results(web, chat, "run_tests")[0].view["result"] == "FAIL" and web.look(chat)["state"] == "waiting"
    web.decide(chat, "approved")
    assert web.look(chat)["state"] == "idle" and json.loads(results(web, chat, "ask_review")[-1].text)["ready"] == [{"screen_id": "climate", "next_step": "implement"}]


def test_undo_puts_the_files_back(store, tmp_path):
    web, app, model = built(store, tmp_path, ("write_file", {"path": "src/test/a.txt", "text": "1"}), ("edit_file", {"path": "src/test/b.txt", "old": "old", "new": "new"}), ("edit_file", {"path": "src/test/b.txt", "old": "new", "new": "newer"}),
                            ("edit_file", {"path": "src/test/c.txt", "old": "old", "new": "new"}), ("edit_file", {"path": "src/test/c.txt", "old": "nothing"}), "done", "ok")
    (app / "src/test").mkdir(parents=True)
    for n in "bc":
        (app / f"src/test/{n}.txt").write_text("old")
    chat = web.say("go", app)
    assert web.look(chat)["changed"] == 3
    (app / "src/test/c.txt").write_text("by hand")
    assert web.post(f"/chats/{chat}/undo").status_code == 200
    assert not (app / "src/test/a.txt").exists() and (app / "src/test/b.txt").read_text() == "old" and (app / "src/test/c.txt").read_text() == "by hand"
    assert "Đã hoàn tác 2 tệp" in web.html(chat) and "c.txt" in web.html(chat) and web.look(chat)["changed"] == 0
    assert web.post(f"/chats/{chat}/undo").status_code == 400
    web.say("tell me", chat=chat)
    assert any("The person undid your changes" in m.text for m in model.seen[-1])


@pytest.mark.parametrize("words", ["chạy test thôi", "test lại đi", "run the tests", "run it again", "chạy kiểm thử", "kiểm tra lại"])
def test_a_wish_to_run_in_both_languages(words):
    from ui_match.chat.guided import Guided
    assert Guided().chat([Message("user", words)], []).tool_calls[-1].name == "status"


def test_the_same_step_again_and_again_ends(store, tmp_path):
    web, app, model = built(store, tmp_path, *[("read_file", {"path": "nothing.kt"})] * 20)
    chat = web.say("go", app)
    rows = results(web, chat, "read_file")
    assert len(rows) == 5 and [x.text.startswith("Refused") for x in rows] == [False, False, True, True, True]
    assert web.look(chat)["state"] == "stopped" and "không đi tiếp được" in web.html(chat) and "Refused" not in web.html(chat)
    model.steps = [("read_file", {"path": f"{i}.kt"}) for i in range(20)]
    web.say("go", chat=chat)
    assert len(results(web, chat, "read_file")) == 5 + harness.FAILED


def test_repairs_end_after_some_rounds(store, tmp_path):
    drawn = {"layers": without("btn_temp_up")}
    steps = [s for i in range(7) for s in (("write_file", {"path": f"app/src/androidTest/java/A{i}.kt", "text": f"// {i}"}), ("run_tests", {}))]
    web, app, model = built(store, tmp_path, ("ask_review", {}), ("ask_review", {}), *steps, "It still differs.", "It still differs.", process=lambda argv, **kw: gradle([], **drawn)(argv, **kw))
    Web(store).say("https://www.figma.com/design/FILE/x", app)
    web.post("/chats/1/stop")
    chat = web.say("go", app)
    web.decide(chat, "approved")
    rows = results(web, chat, "run_tests")
    assert [x.view.get("result") for x in rows[:5]] == ["FAIL"] * 5 and all(x.text.startswith("Refused: climate_default was compared") for x in rows[5:]) and len(rows) == 7


def test_it_does_not_stop_too_early(store, tmp_path):
    web, app, model = built(store, tmp_path, ("ask_review", {}), ("ask_review", {}), ("plan", {"steps": [{"text": "Viết mã", "state": "now"}]}), ("write_file", {"path": "app/src/androidTest/java/A.kt", "text": "// a"}), "All done!",
                            ("run_tests", {}), "", "Finished.", "Nearly finished.", "Really finished.", process=lambda argv, **kw: gradle([])(argv, **kw))
    Web(store).say("https://www.figma.com/design/FILE/x", app)
    web.post("/chats/1/stop")
    chat = web.say("go", app)
    web.decide(chat, "approved")
    assert [x.view["reason"] for x in web.items(chat) if x.role == "note"] == ["run", "empty", "missing", "plan"]
    page = web.html(chat)
    assert "All done!" not in page and "Really finished." in page and "[UI Match]" not in page
    assert "[UI Match] You changed code after the last run" in model.seen[5][-1].text and "Last run: PASS" in model.seen[-1][-1].text
    log = [json.loads(x) for x in web.get(f"/chats/{chat}/log").text.splitlines()]
    assert log[1]["role"] == "user" and any(x.get("name") == "run_tests" and x["seconds"] >= 0 for x in log[1:])


def test_a_small_model_gets_less(store, tmp_path):
    long = "x" * 30_000
    web, app, model = built(store, tmp_path)
    chat = web.say("the first wish", app)
    for i in range(6):
        web.chats._add(chat, role="assistant", args={"calls": [{"id": f"c{i}", "name": "write_file", "args": {"path": "a", "text": long}}]})
        web.chats._add(chat, role="tool", name="write_file", call_id=f"c{i}", text=long)
    refused = []

    def small(messages):
        size = sum(len(m.text) + sum(len(json.dumps(c.args)) for c in m.tool_calls) for m in messages[1:])
        if size > 30_000:
            refused.append(size)
            model.steps.insert(0, small)
            return LLMError("answered 400: maximum context length is 8192 tokens", 400)
        return "ok"
    model.steps = [small]
    web.say("go on", chat=chat)
    assert refused and web.items(chat)[-1].text == "ok"
    last = model.seen[-1]
    assert "the first wish" in last[1].text and any("old result" in m.text or "Earlier steps are left out" in m.text for m in last)
    calls = [c.id for m in last for c in m.tool_calls]
    assert calls == [m.tool_call_id for m in last if m.role == "tool"]


def many(n):
    """A design with `n` screens, each with its own words."""
    return sheet_of(*(layer(f"{100 + i}:1", f"Frame {i}", i % 10 * 2500, i // 10 * 1100, 1920, 720, *(words(f"{100 + i}:{k}", f"Screen {i} says {k} with some more words", i % 10 * 2500 + 50, i // 10 * 1100 + k * 60) for k in range(2, 8))) for i in range(n)))


def sheet_of(*frames):
    notes = [layer(f"{900 + i}:1", f"Note {i} of the designer", 30_000, i * 400, 400, 300, words(f"{900 + i}:2", f"Tap {i} opens the next page of the settings", 30_010, i * 400 + 20)) for i in range(60)]
    return layer("5:0", "IVI", -100, -100, 31_000, 30_000, *frames, *notes)


def test_pictures_come_a_few_at_a_time(store, tmp_path):
    """A model that asks for all pictures at once gets the first ones, and one with little room gets fewer."""
    token.save(store, "figd_x")
    seen = []

    def small(messages):
        seen.append(sum(len(m.images) for m in messages))
        if seen[-1] > 2:
            model.steps.insert(0, small)
            return LLMError("answered 400: the request exceeds the available context size", 400)
        return [("look_at", {"what": "design", "id": f"s{i}"}) for i in range(7, 10)]
    model = Model(("read_design", {"link": LINK}), ("take_screens", {"screens": [{"name": f"S{i}", "node": f"{100 + i}:1"} for i in range(10)]}),
                  [("look_at", {"what": "design", "id": f"s{i}"}) for i in range(10)], small, "ok", "ok", "ok")
    web = Web(store, FakeFigma({"5:0": many(10)}), model)
    chat = web.say(LINK, new_app(tmp_path))
    rows = results(web, chat, "look_at")
    assert [bool(x.images) for x in rows] == [True] * 4 + [False] * 6 + [True] * 2 + [False] and "4 pictures at a time" in rows[4].text and "2 pictures at a time" in rows[-1].text
    assert seen == [4, 2] and web.look(chat)["state"] == "idle"
    last = model.seen[-1]
    assert sum(len(m.images) for m in last) == 2 and any("4 pictures were here, and you see the last 0" in m.text for m in last)


def test_a_large_design_has_pages(store, tmp_path):
    token.save(store, "figd_x")
    found = []

    def read(messages):
        found.append(json.loads(messages[-1].text.partition("\n\n<state>")[0]))
        page, _, pages = found[-1]["page"].partition(",")[0].partition(" of ")
        return ("read_design", {"link": LINK, "page": int(page) + 1}) if page != pages else "ok"
    web = Web(store, FakeFigma({"5:0": many(150)}), Model(("read_design", {"link": LINK}), *[read] * 9))
    web.say(LINK, new_app(tmp_path))
    assert len(found) > 1 and "150 frames in all" in found[0]["page"]
    assert len({f["node"] for r in found for f in r["screens"]}) == 150


def test_broken_answers_of_a_model(store, tmp_path):
    web, app, model = built(store, tmp_path, lambda m: Reply("", [ToolCall("write_file", {"path": "a.txt", "text": "ha"}, "1")], cut=True),
                            'I will look: {"tool": "list_files", "args": {"pattern": "screens.yaml"}}', "ok")
    chat = web.say("go", app)
    assert not (app / "a.txt").exists() and "cut off" in results(web, chat, "write_file")[0].text
    assert "screens.yaml" in results(web, chat, "list_files")[0].text and web.items(chat)[-1].text == "ok"


# ---- From the link to the report without a stop -------------------------------------------------------------------

def test_end_to_end_without_a_model(store, tmp_path):
    token.save(store, "figd_x")
    web, app = Web(store, process=lambda argv, **kw: gradle([])(argv, **kw)), make_repo(tmp_path / "repo")
    chat = web.say("https://www.figma.com/design/FILE/x", app, auto="true")
    seen = web.look(chat)
    assert seen["state"] == "idle" and [x.name for x in web.items(chat) if x.name in ("ask_review", "run_tests", "final_check")] == ["ask_review", "run_tests", "final_check"]
    assert "Trợ lý tự duyệt" in web.html(chat) and "Xem báo cáo và nghiệm thu" in web.html(chat) and seen["plan"].count('<li class="done') == 5 + 5
    page = web.get("/runs/2/report", headers={"accept": "text/html"}).text
    assert "Giao diện giống Figma ở 1/1 màn hình" in page and "Ca kiểm thử do trợ lý tự duyệt" in page and "Trợ lý không xem được ảnh" in page and "Nghiệm thu tất cả" in page
    assert "node-id=" in page and "Chồng lên nhau" in web.get("/runs/2/export?format=html").text
    assert "Đây là lần chạy thường" in web.get("/runs/1/report", headers={"accept": "text/html"}).text
    assert web.post("/runs/2/verify", data={"by": "An"}).status_code == 200
    assert "Đã nghiệm thu bởi An" in web.get("/runs/2/report", headers={"accept": "text/html"}).text
    assert "data-auto checked" in web.get("/", headers={"accept": "text/html"}).text, "the choice holds for the next chat"


def test_what_nobody_wrote_yet_is_said_and_can_be_given_to_the_agent(store, tmp_path):
    token.save(store, "figd_x")
    app = make_repo(tmp_path / "repo")
    yaml = app / "ui-match/screens.yaml"
    yaml.write_text(yaml.read_text(encoding="utf-8").rstrip("\n") + '\n  - id: seat\n    figma_node: "1:2"\n    composable: com.example.climate.ui.SeatScreen\n', encoding="utf-8")
    (app / "ui-match/behaviour").mkdir(exist_ok=True)
    (app / "ui-match/behaviour/climate_default.yaml").write_text("- id: up\n  action: Chạm nút cộng\n  expected: Tăng\n  source: assumed\n", encoding="utf-8")
    model = Model("Xong.", "Xong.")
    web = Web(store, process=lambda argv, **kw: gradle([])(argv, **kw))
    chat = web.say("chạy kiểm thử", app)
    page = web.get("/runs/1/report", headers={"accept": "text/html"}).text
    assert "Kiểm thử còn thiếu" in page and "Giao diện cần viết" in page and "<code>seat</code>" in page and "data-copy" in page and "SeatScreen" in page and "Chạm nút cộng" in page and "Kết nối LLM để trợ lý viết kiểm thử" in page and "/runs/1/build" not in page
    exported = web.get("/runs/1/export?format=html").text
    assert "Kiểm thử còn thiếu" in exported and "Giao diện cần viết" in exported and "<button type=\"button\" class=\"primary\" data-copy>" not in exported
    assert "Kiểm thử còn thiếu" in web.html(chat) and "data-say" not in web.html(chat)
    llm_settings.save(store, {"base_url": "http://x/v1", "model": "m"})
    web.chats.make_llm = lambda: model
    assert 'action="/runs/1/build"' in web.get("/runs/1/report", headers={"accept": "text/html"}).text and "data-say" in web.html(chat)
    assert web.post("/runs/1/build", follow_redirects=False).headers["location"] == f"/chats/{chat}"
    web.chats.wait(chat)
    said = [x.text for x in web.items(chat) if x.role == "user"][-1]
    assert "climate_default/up" in said and "giao diện" not in said, "the agent does not write the UI"


def test_an_agent_is_told_once_what_it_did_not_write():
    from ui_match.chat import harness
    from ui_match.models import ChatItem
    todo = {"ui": ["seat"], "tests": [{"screen": "media", "id": "up", "action": "x"}], "cases": []}
    turn = [ChatItem(id=1, chat_id=1, role="tool", name="ask_review"), ChatItem(id=2, chat_id=1, role="tool", name="run_tests", view={"kind": "run", "result": "PASS", "missing": todo})]
    reason, words = harness.unfinished(turn, [], True)
    assert reason == "missing" and "the test of media/up" in words and "seat" not in words
    assert harness.unfinished(turn[1:], [], True) is None, "only a wish to run it"
    assert harness.unfinished([*turn, ChatItem(id=3, chat_id=1, role="note", view={"reason": "missing"})], [], True) is None
    failed = [turn[0], ChatItem(id=2, chat_id=1, role="tool", name="run_tests", view={"kind": "run", "result": "FAIL"})]
    assert harness.unfinished(failed, [], True)[0] == "hand"
    assert harness.unfinished([*failed, ChatItem(id=3, chat_id=1, role="tool", name="hand_over")], [], True) is None
    planned, left = [ChatItem(id=0, chat_id=1, role="tool", name="plan"), *failed], [{"text": "Kiểm tra lần cuối", "state": "todo"}]
    assert harness.unfinished([*planned, ChatItem(id=3, chat_id=1, role="tool", name="hand_over", view={"found": []})], left, True)[0] == "plan"
    assert harness.unfinished([*planned, ChatItem(id=3, chat_id=1, role="tool", name="hand_over", view={"found": [1]})], left, True) is None, "it is the turn of the person"


def test_an_agent_that_approves_looks_first(store, tmp_path):
    token.save(store, "figd_x")
    model = Model(("read_design", {"link": LINK}), ("take_screens", {"screens": [{"name": "Seat", "node": "6:1"}, {"name": "Wrong", "node": "6:2"}]}), ("ask_review", {}), ("ask_review", {}),
                  [("look_at", {"what": "design", "id": "seat"}), ("look_at", {"what": "design", "id": "wrong"})], ("drop_screens", {"screens": ["wrong"], "why": "old"}), ("ask_person", {"question": "Màu nào?"}),
                  ("ask_review", {}), ("drop_screens", {"screens": ["seat"], "why": "x"}), ("final_check", {}), "ok")
    web, app = Web(store, FakeFigma({"5:0": sheet()}), model), new_app(tmp_path)
    chat = web.say(LINK, app, auto="true")
    asked = results(web, chat, "ask_review")
    assert "no behaviour cases yet" in asked[0].text and "Chưa xem ảnh của seat, wrong" in asked[1].text and asked[2].status == "done" and asked[2].view["agent"] == 1
    assert [x.id for x in repo.load_config(app).screens] == ["seat"] and results(web, chat, "drop_screens")[1].status == "failed"
    assert "most likely answer" in results(web, chat, "ask_person")[0].text and "Chưa có màn hình nào được viết" in results(web, chat, "final_check")[0].text
    assert "END TO END" in model.seen[0][-1].text
    mark = json.loads((app / "ui-match/approvals.json").read_text(encoding="utf-8"))["approved"]["cases:seat"]
    assert mark["auto"] and mark["by"] == "UI Match agent"


def test_the_switch_belongs_to_the_person(store, tmp_path):
    token.save(store, "figd_x")
    model = Model(("read_design", {"link": LINK}), ("take_screens", {"screens": [{"name": "Seat", "node": "6:1"}, {"name": "Media", "node": "6:3"}]}), ("drop_screens", {"screens": ["media"], "why": "x"}),
                  [("look_at", {"what": "design", "id": "seat"}), ("look_at", {"what": "design", "id": "media"})], ("ask_review", {}), ("ask_review", {}), "done")
    web = Web(store, FakeFigma({"5:0": sheet()}), model)
    chat = web.say(LINK, new_app(tmp_path))
    assert "Chỉ người dùng" in results(web, chat, "drop_screens")[0].text and web.look(chat)["state"] == "waiting"
    assert 'class="wait"' in web.look(chat)["plan"]
    assert web.post(f"/chats/{chat}/auto", data={"on": "true"}).json() == {"auto": True}
    web.chats.wait(chat)
    assert web.look(chat)["state"] == "idle" and results(web, chat, "ask_review")[-1].view["agent"] == 2
    assert web.post(f"/chats/{chat}/auto", data={"on": "false"}).json() == {"auto": False} and not web.chats._chat(chat).auto
    assert not any("auto" in s["name"] for s in Toolbox.specs())


def test_what_looks_wrong_is_said(flow):
    from ui_match.models import Design
    from ui_match.services import evidence
    from ui_match.store import latest_design, screens_of
    flow.ready()
    screen = screens_of(flow.s, flow.project.id)[0]
    file = flow.store.design_file(latest_design(flow.s, screen.id).id)
    config = repo.load_config(flow.root)
    assert evidence.suspicious(flow.store, flow.s, [screen], config, [screen.name]) == {}
    from PIL import Image
    Image.new("RGB", Image.open(file).size, "#101010").save(file)
    assert "một màu" in evidence.suspicious(flow.store, flow.s, [screen], config, [screen.name])[screen.name][0]


def test_the_flow_shows_what_really_ran():
    from ui_match.chat.flow import flow as chart
    from ui_match.models import Chat, ChatItem
    n = iter(range(1, 99))

    def tool(name, status="done", **view):
        return ChatItem(id=next(n), chat_id=1, role="tool", name=name, status=status, view=view, meta={"seconds": 2})

    def run(name, *states):
        return tool(name, kind="run", result="PASS" if set(states) == {"PASS"} else "FAIL", rows=[{"status": x} for x in states])

    def states(items, state="working"):
        return " ".join(r["state"] for r in chart(Chat(state=state), items))
    code = lambda: tool("write_file", path="app/src/androidTest/java/A.kt")  # noqa: E731
    items = [ChatItem(id=next(n), chat_id=1, role="user", text="https://www.figma.com/design/F/x")]
    assert states(items) == "now todo todo todo todo todo todo todo"
    items += [tool("read_design", kind="design", screens=2), tool("take_screens"), tool("write_file", path="ui-match/behaviour/a.yaml")]
    assert states(items) == "done now todo todo todo todo todo todo"
    assert states([*items, tool("ask_review", "waiting", need="review")], "waiting") == "done done wait todo todo todo todo todo"
    items += [tool("ask_review"), code(), tool("read_file")]
    assert states(items) == "done done done now todo todo todo todo"
    assert states([*items, tool("run_tests", "running")]) == "done done done done now todo todo todo"
    items += [ChatItem(id=next(n), chat_id=1, role="tool", name="edit_file", status="done", args={"new": "source: assumed\n  test: a.B#c"}, view={"path": "ui-match/behaviour/a.yaml"})]
    assert states(items) == "done done done now todo todo todo todo" and chart(Chat(state="idle"), items)[3]["note"] == "1 tệp", "the name of a test does not change the case"
    items += [run("run_tests", "PASS", "FAIL")]
    assert states(items) == "done done done done fail now todo todo" and chart(Chat(state="idle"), items)[4]["note"] == "1/2 đạt"
    listed = [*items, tool("hand_over", kind="handoff", found=[1])]
    assert states(listed) == states(listed, "idle") == "done done done done fail wait todo todo" and chart(Chat(state="idle"), listed)[5]["note"] == "1 màn hình"
    again = [*listed, tool("run_tests", "running")]
    assert states(again) == "done done done done now done todo todo" and not chart(Chat(state="working"), again)[4]["note"], "no numbers of the run before"
    assert states([*listed, run("run_tests", "PASS")]) == "done done done done done done now todo"
    items += [code()]
    assert states(items) == "done done done now old todo todo todo", "a run before a change says nothing any more"
    items += [run("run_tests", "PASS", "PASS")]
    assert states(items) == "done done done done done skip now todo" and chart(Chat(state="idle"), items)[4]["rounds"] == 2
    items += [run("final_check", "PASS", "PASS")]
    assert states(items, "idle") == "done done done done done skip done wait"
    assert states([*items, code()], "idle") == "done done done done old skip old todo"


def test_the_list_for_the_other_agent(store, tmp_path):
    """Elements that are absent or wrong, and the behaviour tests that fail, in the language of who copies it."""
    from ui_match import i18n
    from ui_match.services import handoff
    web, app, model = built(store, tmp_path, ("ask_review", {}), ("ask_review", {}), ("run_tests", {}), ("hand_over", {}), "Hết.", "Hết.", process=lambda argv, **kw: gradle([], layers=without("btn_temp_up"))(argv, **kw))
    Web(store).say("https://www.figma.com/design/FILE/x", app)
    web.post("/chats/1/stop")
    chat = web.say("go", app)
    web.decide(chat, "approved")
    found = results(web, chat, "hand_over")[-1].view["found"]
    assert [r["screen"] for r in found] == ["climate_default"] and not found[0]["new"] and [x["id"] for x in found[0]["absent"]] == ["btn_temp_up"]
    words = handoff.text(found)
    assert "- [ ] btn_temp_up" in words and "ui-match/specs/climate_default.json" in words and found[0]["file"] in words and (app / found[0]["file"]).is_file()
    page = web.get("/runs/1/report", headers={"accept": "text/html"}).text
    assert "Giao diện cần viết" in page and "- [ ] btn_temp_up" in page
    mark = i18n.current.set("en")
    try:
        english = handoff.text(found)
    finally:
        i18n.current.reset(mark)
    assert "Elements that are absent:" in english and "Chỉ sửa" not in english


# ---- Files -----------------------------------------------------------------------------------------------------

def test_what_the_agent_may_change(flow):
    flow.ready()
    root, config = flow.root, repo.load_config(flow.root)
    generated = next(p for p in codegen.generate(config, config.read_lock()) if p.suffix == ".kt").relative_to(root).as_posix()
    for path in ("../out.txt", "/etc/../../x", ".git/config", "app/build/x.kt", "local.properties", "release.jks", generated, "app/src/main/java/com/example/climate/ui/ClimateScreen.kt", "app/src/main/java/com/example/test/A.kt", "README.md", "ui-match/specs/climate_default.json", "ui-match/ui-match.lock.json"):
        with pytest.raises(UserError):
            files.write(root, path, "x")
    assert not (root.parent / "out.txt").exists()
    with pytest.raises(UserError):
        files.read(root, "local.properties")
    test = "app/src/androidTest/java/T.kt"
    files.write(root, test, "@Test\nfun a() {}\n@Test\nfun b() {}\n")
    for worse in ("@Test\nfun a() {}\n", "@Ignore\n@Test\nfun a() {}\n@Test\nfun b() {}\n"):
        with pytest.raises(UserError, match="kiểm thử"):
            files.write(root, test, worse)
    done = files.edit(root, test, "fun b() {}", "fun b() { c() }")
    assert (done["added"], done["removed"], done["new"]) == (1, 1, False)
    with pytest.raises(UserError, match="2 lần"):
        files.edit(root, test, "@Test", "x")
    (root / "ui-match/behaviour").mkdir(exist_ok=True)
    (root / "ui-match/behaviour/win.yaml").write_bytes(b"a\r\nb\r\n")
    files.edit(root, "ui-match/behaviour/win.yaml", "b", "c")
    assert (root / "ui-match/behaviour/win.yaml").read_bytes() == b"a\r\nc\r\n"
    assert files.listing(root, "androidTest/java/T.kt")["files"] == [test] and files.search(root, "c(")["found"][0].startswith("app")


def test_text_of_a_model_is_safe():
    page = text.html("# T\n\n<script>x</script> **b** `<i>` [a](javascript:x) [b](https://x.y/z)\n- one\n- two\n\n```kotlin\nval a = 1 < 2\n```")
    assert "<script" not in page and "<b>b</b>" in page and "<code>&lt;i&gt;</code>" in page and "javascript:x)" in page and 'href="javascript' not in page
    assert '<a href="https://x.y/z"' in page and "<li>two</li>" in page and "val a = 1 &lt; 2" in page and "<h3>T</h3>" in page


# ---- The model -------------------------------------------------------------------------------------------------

def test_connecting_a_model(web_llm):
    web, asked, plays = web_llm
    assert web.post("/llm", data={"base_url": "ftp://x", "model": "m"}).status_code == 400
    r = web.post("/llm", data={"base_url": "http://llm.example/v1/chat/completions", "model": "m", "api_key": "secret-1"})
    assert r.status_code == 200 and r.json()["ready"] and "secret-1" not in r.text and "secret-1" not in web.get("/").text
    assert llm_settings.saved(web.store) == {"base_url": "http://llm.example/v1", "model": "m", "api_key": "secret-1"}
    web.post("/llm", data={"base_url": "http://llm.example/v1", "model": "m2"})
    assert asked[-1]["key"] == "secret-1", "the saved key stays with its address"
    web.post("/llm", data={"base_url": "http://other.example/v1", "model": "m2"})
    assert asked[-1]["key"] == "", "and is never sent to another one"
    plays["images"], plays["tools"] = False, False
    assert web.post("/llm", data={"base_url": "http://llm.example/v1", "model": "small"}).status_code == 200
    assert llm_settings.saved(web.store)["tools"] == "prompt" and llm_settings.saved(web.store)["images"] is False
    plays["status"] = 401
    r = web.post("/llm", data={"base_url": "http://llm.example/v1", "model": "x"})
    assert r.status_code == 400 and "401" in r.json()["detail"]
    assert web.post("/llm/delete").json()["ready"] is False


@pytest.fixture
def web_llm(store, monkeypatch):
    asked, plays = [], {"images": True, "tools": True, "status": 200}

    def post(self, body):
        asked.append({"url": self.url, "key": self.api_key, "body": body})
        if plays["status"] != 200:
            raise LLMError(f"answered {plays['status']}", plays["status"])
        if not plays["images"] and isinstance(body["messages"][-1]["content"], list) or not plays["tools"] and "tools" in body:
            raise LLMError("answered 400: not supported", 400)
        if "tools" in body:
            return {"choices": [{"message": {"tool_calls": [{"id": "1", "function": {"name": "ready", "arguments": '{"color": "Red"}'}}]}}]}
        return {"choices": [{"message": {"content": 'Sure: {"tool": "ready", "args": {"color": "red"}}'}}]}
    monkeypatch.setattr(OpenAICompatibleLLM, "post", post)
    return Web(store), asked, plays


def test_an_own_model_file_wins(store):
    (store.dir / llm_settings.FILE).write_text("from ui_match.llm import PromptLLM\nclass InternalLLM(PromptLLM):\n    supports_images = False\n    def __init__(self, model=''):\n        self.model = model\n"
                                               "    def ask(self, messages):\n        return 'Hello from ' + (self.model or 'here')\n")
    web = Web(store)
    chat = web.say("hi")
    assert web.items(chat)[-1].text == "Hello from here" and "internal_llm.py" in web.get("/").text
    (store.dir / llm_settings.FILE).write_text("oops(")
    web.say("hi", chat=chat)
    assert "SyntaxError" in web.items(chat)[-1].text


KIT_FILE = Path(__file__).resolve().parents[1] / "kit" / llm_settings.FILE


def internal_file(tmp_path, monkeypatch, answers, **changes):
    """The file of the kit after a person filled it in. `answers`: what the service says, `sent`: what it got."""
    text, sent, file = KIT_FILE.read_text(encoding="utf-8"), [], tmp_path / "kit" / llm_settings.FILE
    for name, value in {"URL": "https://llm.example/chat", "MODEL": "big", **changes}.items():
        text = re.sub(rf"^{name} = .*$", f"{name} = {value!r}", text, count=1, flags=re.M)
    file.parent.mkdir(exist_ok=True)
    file.write_text(text, encoding="utf-8")
    monkeypatch.setenv("UI_MATCH_LLM", str(file))

    def urlopen(request, **_):
        sent.append(json.loads(request.data))
        answer = answers.pop(0) if len(answers) > 1 else answers[0]
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(json.dumps(answer).encode())
    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    return sent


def says(text=None, **call):
    return {"choices": [{"message": {"content": text, "tool_calls": [{"id": "1", "function": call}] if call else None}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 7}}


def test_the_file_of_the_kit_is_off_until_it_has_an_address(store, tmp_path, monkeypatch):
    internal_file(tmp_path, monkeypatch, [says("x")], URL="")
    assert llm_settings.create(store) is None and not llm_settings.shown(store)["ready"]
    assert llm_settings.check(store)[0][0] is False


def test_the_file_of_the_kit_with_tools(store, tmp_path, monkeypatch):
    sent = internal_file(tmp_path, monkeypatch, [says("Hello"), says(name="ready", arguments='{"color": "red"}')])
    assert all(ok for ok, _ in llm_settings.check(store)) and llm_settings.shown(store)["file"].endswith(llm_settings.FILE)
    assert sent[1]["model"] == "big" and sent[1]["tools"][0]["function"]["name"] == "ready"
    assert any(part["type"] == "image_url" for m in sent[1]["messages"] if isinstance(m["content"], list) for part in m["content"])


def test_the_file_of_the_kit_with_tools_as_text(store, tmp_path, monkeypatch):
    sent = internal_file(tmp_path, monkeypatch, [says("Hello"), says('Sure: {"tool": "ready", "args": {"color": "red"}}')], TOOLS="text", IMAGES=False)
    assert all(ok for ok, _ in llm_settings.check(store)) and "tools" not in sent[1] and "ready" in json.dumps(sent[1])


def test_the_file_of_the_kit_says_what_is_wrong(store, tmp_path, monkeypatch):
    internal_file(tmp_path, monkeypatch, [{"output": "Hello"}])
    assert "read_answer" in llm_settings.check(store)[-1][1] and '"output": "Hello"' in llm_settings.check(store)[-1][1]
    internal_file(tmp_path, monkeypatch, [urllib.error.HTTPError("u", 401, "no", {}, io.BytesIO(b"bad key"))])
    assert "answered 401: bad key" in llm_settings.check(store)[-1][1]
    assert cli.main(["llm", "--data", str(store.dir)]) == 2


def test_messages_in_the_format_of_the_service():
    llm = OpenAICompatibleLLM("http://x/v1", "m")
    body = llm.build_body([Message("user", "a", [b"\xff\xd8"]), Message("assistant", "", tool_calls=[ToolCall("t", {"a": 1}, "1")]), Message("tool", "r", tool_call_id="1")], Toolbox.specs())
    assert body["messages"][1]["tool_calls"][0]["function"]["arguments"] == '{"a": 1}' and body["messages"][2]["tool_call_id"] == "1"
    assert {t["function"]["name"] for t in body["tools"]} >= {"read_design", "take_screens", "ask_review", "run_tests", "edit_file"}
    json.dumps(body)


def test_a_model_that_never_ends_is_asked_once(monkeypatch):
    asked = []

    def slow(*a, **k):
        asked.append(1)
        raise TimeoutError("timed out")
    monkeypatch.setattr("urllib.request.urlopen", slow)
    with pytest.raises(LLMError, match="did not finish"):
        OpenAICompatibleLLM("http://x/v1", "m").ask([Message("user", "a")])
    assert len(asked) == 1
