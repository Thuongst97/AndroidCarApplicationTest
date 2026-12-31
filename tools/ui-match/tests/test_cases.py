"""Test cases from a Figma link alone, before the app has any UI."""
import json
import re

import pytest
from helpers import LAYERS, FakeDevice, FakeFigma, fake_process, figma_frame, png

from ui_match import cli
from ui_match.services import cases, start, token, workflow
from ui_match.services.repo import load_config
from ui_match.store import Store, UserError, screens_of

FILE = "https://www.figma.com/design/FILE/Climate"
GRADLE = 'android {\n    namespace = "com.example.climate"\n    defaultConfig {\n        applicationId = "com.example.climate"\n    }\n}\n'


def frame(node, name):
    layers = [(n, b, t, f"{node}{i}") for i, (n, b, t, _) in enumerate(LAYERS)]
    return figma_frame(layers, node) | {"name": name}


@pytest.fixture
def ui(tmp_path, monkeypatch, capsys):
    root = tmp_path / "My App"
    (root / "app/src/main/java").mkdir(parents=True)
    (root / "settings.gradle.kts").touch()
    (root / "app/build.gradle.kts").write_text(GRADLE + "// ui-test-junit4", encoding="utf-8")
    for folder in ("debug", "androidTest/debug"):
        (root / "app/build/outputs/apk" / folder).mkdir(parents=True)
        (root / "app/build/outputs/apk" / folder / "app.apk").write_bytes(b"apk")
    monkeypatch.chdir(root)
    monkeypatch.setenv("UI_MATCH_DATA", str(tmp_path / "data"))
    icon = figma_frame([], "9:1") | {"name": "Icon"}
    icon["absoluteBoundingBox"] = {"x": 0, "y": 0, "width": 24, "height": 24}
    figma = FakeFigma({"1:1": frame("1:1", "Điều hòa / Mặc định"), "2:1": frame("2:1", "Điều hòa / Tắt"), "3:1": frame("3:1", "Home"), "9:1": icon})

    def call(*argv):
        code = cli.main(list(argv), figma_client=figma.client, serials=lambda: ["fake"],
                        execution={"device_factory": call.device, "process": fake_process([])})
        out = capsys.readouterr()
        call.err = out.err
        return code, json.loads(out.out) if "--json" in argv and out.out else out.out
    call.root, call.figma, call.device = root, figma, FakeDevice([])
    return call


def test_every_screen_gets_a_case_a_picture_and_a_red_test(ui):
    code, data = ui("cases", FILE, "--json")
    assert code == 0, ui.err
    ids = ["dieu_hoa_mac_dinh", "dieu_hoa_tat", "home"]
    assert [c["screen_id"] for c in data["cases"]] == ids and data["skipped_frames"] == ["9:1"]
    assert len(ui.figma.requests) == 3 + 3, "three calls to the API, and one download per picture"
    for c in data["cases"]:
        text = (ui.root / c["case"]).read_text(encoding="utf-8")
        assert (ui.root / c["image"]).read_bytes() == png() and f"](../specs/{c['screen_id']}.png)" in text
        assert "| `btn_temp_up` |  | 400, 200 | 96 × 96 |" in text and "| 24.0° | 400, 40 | 120 × 30 | 24 sp, weight 400 | #FFFFFF |" in text
    config = load_config(ui.root)
    assert (config.package, config.module, config.project) == ("com.example.climate", ":app", "my_app")
    screens = ui.root / "app/src/main/java/com/example/climate/ui"
    assert {p.name for p in screens.glob("*Screen.kt")} == {"DieuHoaScreen.kt", "HomeScreen.kt"}
    test = (ui.root / "app/src/androidTest/java/com/example/climate/uimatch/DieuHoaFigmaTest.kt").read_text(encoding="utf-8")
    assert "fun dieu_hoa_tat()" in test and "DieuHoaScreen()" in test and "ui-match/cases/dieu_hoa_tat.md" in test
    assert len(data["todo"]) == 1 and "fixture" in data["todo"][0], "two states of one screen"
    code, status = ui("status", "--json")
    assert {(x["state"], x["next_step"]) for x in status["screens"]} == {("NEW", "review_cases")}
    code, data = ui("run", "--on-device", "--screen", "home", "--build", "--json")
    assert code == 1 and {f["check"] for f in data["screens"][0]["findings"]} == {"presence"}


def test_running_again_changes_nothing_and_keeps_the_code(ui):
    ui("cases", FILE)
    path = ui.root / "app/src/main/java/com/example/climate/ui/HomeScreen.kt"
    path.write_text(path.read_text(encoding="utf-8").replace("{\n}", '{\n    Text("Hi")\n}'), encoding="utf-8")
    yaml = ui.root / "ui-match/screens.yaml"
    yaml.write_text(yaml.read_text(encoding="utf-8").replace("frame_unit: dp", "frame_unit: dp  # ours"), encoding="utf-8")
    before = {p: p.read_bytes() for p in ui.root.rglob("*") if p.is_file()}
    code, data = ui("cases", FILE, "--json")
    assert code == 0 and data["changed_files"] == data["empty_screens"] == []
    assert before == {p: p.read_bytes() for p in ui.root.rglob("*") if p.is_file()}
    states = {x["screen_id"]: x["state"] for x in ui("status", "--json")[1]["screens"]}
    assert states["home"] == "PARTIAL" and states["dieu_hoa_tat"] == "NEW"


def test_one_frame_then_another(ui):
    assert ui("cases", f"{FILE}?node-id=3-1")[0] == 0
    assert [x.id for x in load_config(ui.root).screens] == ["home"]
    assert ui("cases", FILE, "--frame", "2-1")[0] == 0
    assert [x.id for x in load_config(ui.root).screens] == ["home", "dieu_hoa_tat"]
    before = (ui.root / "ui-match/screens.yaml").read_bytes()
    assert ui("cases", f"{FILE}?node-id=77-1")[0] == 2 and "?node-id" in ui.err
    assert ui("cases", "https://www.figma.com/design/OTHER/x")[0] == 2
    assert (ui.root / "ui-match/screens.yaml").read_bytes() == before


def test_an_edited_case_fails_verify(ui):
    from ui_match.services import codegen
    ui("cases", FILE)
    config = load_config(ui.root)
    assert codegen.edited_files(config, config.read_lock()) == []
    path = ui.root / "ui-match/cases/home.md"
    path.write_text(path.read_text(encoding="utf-8").replace("400, 200", "300, 200"), encoding="utf-8")
    assert codegen.edited_files(config, config.read_lock()) == ["ui-match/cases/home.md"]


def test_which_module(ui, monkeypatch):
    (ui.root / "car").mkdir()
    (ui.root / "car/build.gradle").write_text(GRADLE.replace("climate", "car").replace(" = ", " "), encoding="utf-8")
    assert ui("cases", FILE)[0] == 2 and ":app, :car" in ui.err and not (ui.root / "ui-match").exists()
    code, data = ui("cases", FILE, "--module", "car", "--json")
    assert code == 0 and load_config(ui.root).package == "com.example.car"
    assert any("ui-test-junit4" in h for h in data["todo"])
    monkeypatch.chdir(ui.root.parent)
    assert ui("cases", FILE)[0] == 2 and "settings.gradle" in ui.err


HEAD = "project: a\n"
ROW = {"id": "new", "figma_node": "5:5", "composable": "a.b.NewScreen"}


@pytest.mark.parametrize("text", [
    "screens: []\n", "", "screens:\n- id: old\n  x: 1\n", "screens:\n  # ours\n  - id: old\n    x: 1\n\n# end\n",
    "screens:   # list\n    - id: old\n      x: 1\nandroid:\n  module: b\n", "screens:\nandroid:\n  module: b\n"])
def test_screens_are_added_to_the_text(text):
    import yaml
    before = yaml.safe_load(HEAD + text)
    out = start.with_screens(HEAD + text, [ROW])
    after = yaml.safe_load(out)
    assert after["screens"] == [*(before.get("screens") or []), ROW]
    assert {k: v for k, v in after.items() if k != "screens"} == {k: v for k, v in before.items() if k != "screens"}
    assert re.findall("#.*", out) == re.findall("#.*", text)


def test_a_list_on_one_line_is_refused():
    with pytest.raises(UserError):
        start.with_screens(HEAD + "screens: [{id: a}]\n", [ROW])


def test_names():
    assert start.screen_id("3D", set()) == "screen_3d" and start.screen_id("05 Đèn", set()) == "den" and start.screen_id("Object", set()) == "screen_object"
    assert start.screen_id("Home", {"home", "home_2"}) == "home_3" and start.screen_id("温度", set()) == "screen"
    assert [start.composable_name(n) for n in ("Climate / Off", "home screen", "3D view", "温度", "05 Seats")] == \
        ["ClimateScreen", "HomeScreen", "Figma3dViewScreen", "FigmaScreen", "SeatsScreen"]


def test_text_of_the_design_cannot_break_the_table():
    spec = {"frame": {"w": 1, "h": 1, "unit": "dp"}, "elements": [
        {"id": "a", "text": "x | y\n<b>", "bounds_dp": {"x": 0, "y": 0, "w": 1, "h": 1}, "text_style": None}]}
    assert r"| `a` | x \| y \<b\> | 0, 0 |" in cases.markdown("s", spec, "t")


def test_the_page_needs_no_app(store):
    from test_web import Web
    web = Web(store)
    p = web.project(name="climate")
    assert "designs" in web.get(f"/projects/{p}/cases").text
    web.upload(p, "quick")
    assert "Thiết kế này chỉ có ảnh" in web.get(f"/projects/{p}/cases").text
    r = web.post(f"/projects/{p}/designs/figma-sync", data={"node": "1:1", "screen_1:1": "climate", "file_key": "FILE"})
    assert r.status_code == 200, r.text
    page = web.get(f"/projects/{p}/cases?screen=climate").text
    assert "400, 200" in page and "96 × 96 dp" in page and "“24.0°”" in page


# What the screen does ---------------------------------------------------------------------------------------------

BEHAVIOUR = """- id: temp_up
  action: Tap +
  expected: 24.0 becomes 24.5
  source: user
- id: at_the_limit
  action: Tap + at 30
  expected: Nothing changes
  source: assumed
"""
SCREEN = "climate_default"


def write_cases(flow, text):
    path = flow.root / f"ui-match/behaviour/{SCREEN}.yaml"
    path.parent.mkdir(exist_ok=True)
    path.write_text(text, encoding="utf-8")


def person(flow, notes=None):
    rows = cases.behaviour(workflow.config_of(flow.project), SCREEN)
    ok = workflow.review_cases(flow.store, flow.s, flow.project, flow.screen, "An", notes or {}, cases.content_hash(rows))
    flow.s.commit()
    return ok


@pytest.fixture
def new(store, tmp_path):
    """A screen that exists only in Figma."""
    from conftest import Flow
    from helpers import make_repo
    flow = Flow(store, make_repo(tmp_path / "repo", implemented=False))
    flow.sync(), flow.gen()
    write_cases(flow, BEHAVIOUR)
    return flow


def test_one_stop_for_a_new_screen(new):
    assert new.status()["next_step"] == "review_cases"
    assert not person(new, {"at_the_limit": "The limit is 28", "unknown": "x"})
    row = new.status()
    assert row["next_step"] == "edit_cases" and row["cases"]["notes"] == {"at_the_limit": "The limit is 28"}
    write_cases(new, BEHAVIOUR.replace("30", "28"))
    assert new.status()["next_step"] == "review_cases", "changed after the review"
    assert person(new)
    row = new.status()
    assert (row["next_step"], row["needs_confirmation"], row["cases"]["without_test"]) == ("implement", False, ["temp_up", "at_the_limit"])
    write_cases(new, BEHAVIOUR.replace("30", "28").replace("source: user\n", "source: user\n  test: com.example.ClimateTest#opens\n"))
    assert new.status()["next_step"] == "implement", "adding the test is not a change"


def test_an_old_page_cannot_approve(new):
    with pytest.raises(UserError, match="Tải lại"):
        workflow.review_cases(new.store, new.s, new.project, new.screen, "An", {}, "sha256:old")
    with pytest.raises(UserError):
        workflow.review_cases(new.store, new.s, new.project, new.screen, " ", {}, cases.content_hash(cases.behaviour(workflow.config_of(new.project), SCREEN)))


def test_the_review_is_shared_through_git(new, tmp_path):
    person(new)
    store = Store(tmp_path / "other")
    with store.session() as s:
        project = workflow.open_repo(store, s, new.root)
        from ui_match.services import pipeline
        assert pipeline.status(store, s, project, workflow.config_of(project))[0]["cases"]["review"] == "approved"
        assert screens_of(s, project.id)[0].mapping


def test_verify_wants_every_approved_case_tested(flow):
    write_cases(flow.ready(), BEHAVIOUR)
    assert flow.run("verify").violations == [f"Ca kiểm thử của {SCREEN} chưa được người duyệt."]
    person(flow)
    assert flow.run("verify").violations == [f"Ca kiểm thử {SCREEN}/temp_up chưa có kiểm thử.", f"Ca kiểm thử {SCREEN}/at_the_limit chưa có kiểm thử."]
    test = "com.example.ClimateTest#opens"
    write_cases(flow, "".join(f"{c.rstrip()}\n  test: {t}\n" for c, t in zip(BEHAVIOUR.split("- id: at")[:1] + ["- id: at" + BEHAVIOUR.split("- id: at")[1]], (test, "a.B#gone"))))
    run = flow.run("verify")
    assert run.status == "FAIL" and run.violations == [f"Ca kiểm thử {SCREEN}/at_the_limit: không thấy kiểm thử a.B#gone đạt."]
    flow.device.existing.append("a.B#gone")
    assert flow.run("verify").status == "PASS"


@pytest.mark.parametrize("text, words", [
    ("a: 1", "danh sách"), ("- id: a\n", "thiếu action"), ("- [", "cú pháp"), (BEHAVIOUR.replace("assumed", "guess"), "source"),
    (BEHAVIOUR.replace("at_the_limit", "temp_up"), "trùng"), (BEHAVIOUR + "  test: opens\n", "ClimateScreenTest")])
def test_mistakes_in_the_cases_are_explained(new, text, words):
    write_cases(new, text)
    with pytest.raises(UserError, match=words):
        cases.behaviour(workflow.config_of(new.project), SCREEN)


def test_review_in_the_web_app(new):
    from test_web import Web
    web, p = Web(new.store), new.project.id
    html = {"accept": "text/html"}
    text = web.get(f"/projects/{p}/cases").text
    assert "Trợ lý tự đoán" in text and text.index("Tap + at 30") < text.index("24.0 becomes 24.5"), "guesses come first"
    assert text.index('class="case-names"') < text.index('class="viewer case-picture"') < text.index('data-key="case-behaviour"') < text.index('data-key="case-appearance"')
    assert "Chưa chạy" in text and set(re.findall('data-box="(.*?)"', text)) == set(re.findall('data-spot="(.*?)"', text)) != set()
    seen = re.search('name="seen" value="(.*?)"', text)[1]
    r = web.post(f"/projects/{p}/cases/{SCREEN}", data={"seen": seen, "by": "An", "note_temp_up": "No <b>", "note_": ""}, headers=html)
    assert "Đã gửi góp ý" in r.text and "No &lt;b&gt;" in r.text
    r = web.post(f"/projects/{p}/cases/{SCREEN}", data={"seen": seen, "by": "An", "note_temp_up": ""}, headers=html)
    assert "không còn màn hình nào chờ duyệt" in r.text and "Đã duyệt bởi An" in r.text
    write_cases(new, "- [")
    assert web.get(f"/projects/{p}/cases").status_code == 400


def test_every_screen_can_be_approved_or_rejected(flow):
    from test_web import Web
    flow.sync(), flow.gen()
    assert flow.status()["next_step"] == "run"
    from ui_match.services import review
    web, at, html = Web(flow.store), f"/projects/{flow.project.id}/cases", {"accept": "text/html"}
    text = web.get(at).text
    assert 'value="yes"' in text and 'value="no"' in text and "Chờ duyệt" in text, "also of a screen that the app already has"
    assert review.look(flow.store, flow.project.id, ["climate_default"])["waiting"] == ["climate_default"], "the agent waits for the answer"
    data = {"by": "An", "seen": re.search('name="seen" value="(.*?)"', text)[1]}
    r = web.post(f"{at}/climate_default", data={**data, "decision": "no", "note_": " "}, headers=html)
    assert r.status_code == 400 and "Ghi chỗ sai" in r.text
    assert "Chờ trợ lý sửa" in web.post(f"{at}/climate_default", data={**data, "decision": "no", "note_": "Wrong frame"}, headers=html).text
    assert review.look(flow.store, flow.project.id, ["climate_default"])["edit"][0]["notes"] == {"": "Wrong frame"}
    assert "Đã duyệt bởi An" in web.post(f"{at}/climate_default", data={**data, "decision": "yes", "note_": ""}, headers=html).text
    assert review.look(flow.store, flow.project.id, ["climate_default"])["done"]


def test_a_project_without_a_repository_is_reviewed_too(store):
    from test_web import Web
    web = Web(store)
    p = web.project(name="alone")
    web.upload(p)
    at = f"/projects/{p}/cases"
    seen = re.search('name="seen" value="(.*?)"', web.get(at).text)[1]
    html = {"accept": "text/html"}
    assert "Chờ trợ lý sửa" in web.post(f"{at}/climate", data={"by": "An", "seen": seen, "decision": "no", "note_": "Old"}, headers=html).text
    assert "Đã duyệt bởi An" in web.post(f"{at}/climate", data={"by": "An", "seen": seen, "decision": "yes"}, headers=html).text


def test_a_new_app_from_the_web(ui, store):
    from test_web import Web
    web = Web(store)
    web.figma = ui.figma
    web.app.state.figma = lambda value=None: ui.figma.client(value or "saved")
    folder = str(ui.root)
    assert "Dán liên kết Figma" in web.post("/projects", data={"repo_dir": folder}).json()["detail"]
    assert "token" in web.post("/projects", data={"repo_dir": folder, "link": FILE}).json()["detail"]
    assert "Không có thư mục" in web.post("/projects", data={"repo_dir": folder + "x"}).json()["detail"]
    r = web.post("/projects", data={"repo_dir": folder, "link": f"{FILE}?node-id=3-1", "token": "figd_x"}, headers={"accept": "text/html"})
    assert r.status_code == 200 and "btn_temp_up" in r.text and "home" in r.text, r.text
    assert token.get(store) == "figd_x"
    p = r.url.path.split("/")[2]
    text = web.post(f"/projects/{p}/designs/figma-check", data={"link": FILE}).text
    assert 'name="name_1:1"' in text
    r = web.post(f"/projects/{p}/designs/figma-sync", data={"file_key": "FILE", "node": ["2:1"], "screen_2:1": "off", "name_2:1": "Climate / Off"})
    assert r.status_code == 200, r.text
    assert [(x.id, x.name) for x in load_config(ui.root).screens] == [("home", "HomeScreen"), ("off", "ClimateScreen")]


# ---- Components: a button or a popup on its own ------------------------------------------------------------

def part(node, name, kind="COMPONENT"):
    layers = [("btn_play", (0, 0, 120, 48), None, f"{node}1"), ("Label", (40, 14, 40, 20), "Play", f"{node}2")]
    found = figma_frame(layers, node) | {"name": name, "type": kind}
    found["absoluteBoundingBox"] = {"x": 0, "y": 0, "width": 120, "height": 48}
    return found


def test_which_frames_are_components():
    screen = {"type": "FRAME", "w": 800, "h": 480}
    popup, bar = {"type": "FRAME", "w": 280, "h": 140}, {"type": "FRAME", "w": 800, "h": 460}
    button = {"type": "COMPONENT", "w": 120, "h": 48}
    assert [start.is_component(f, [screen, popup, bar, button]) for f in (screen, popup, bar, button)] == [False, True, False, True]
    assert start.composable_name("Play button / State=Pressed", component=True) == "PlayButton"


def test_the_frame_of_a_component_is_compared_too():
    text = start.with_screens("project: x\nscreens: []\n", [{"id": "play", "figma_node": "9:1", "composable": "a.b.Play", "component": True}])
    assert "    component: true\n" in text
    from ui_match.services import figma
    spec = figma.to_spec(part("9:1", "Play"), "play", "FILE", "dp", None, background="#101216")
    assert spec["frame"] == {"w": 120, "h": 48, "unit": "dp", "background": "#101216"}
    assert spec["elements"][0]["id"] == "ui_component" and spec["elements"][0]["bounds_dp"] == {"x": 0, "y": 0, "w": 120, "h": 48}


def test_a_component_is_shown_alone(ui):
    code, data = ui("cases", FILE, "--frame", "9:1", "--json")
    assert code == 0 and data["cases"][0]["screen_id"] == "icon"
    assert "component: true" in (ui.root / "ui-match/screens.yaml").read_text(encoding="utf-8")
    assert "alone" in (ui.root / "ui-match/cases/icon.md").read_text(encoding="utf-8")
    test = (ui.root / "app/src/androidTest/java/com/example/climate/uimatch/IconFigmaTest.kt").read_text(encoding="utf-8")
    assert "UiMatchComponent(24.0f, 24.0f, isPx = false, background = 0xFFFFFFFF) { Icon() }" in test
    assert not ui("gen", "--json")[0]


def test_figma_leaves_the_background_out():
    import io
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGBA", (4, 4), (0, 0, 0, 0)).save(out, "PNG")
    assert Image.open(io.BytesIO(workflow.on_background(out.getvalue(), "#101216"))).getpixel((1, 1)) == (16, 18, 22)


def test_a_design_without_a_repository(ui, store):
    from test_web import Web
    from ui_match.services import figma as figma_service
    web = Web(store)
    web.app.state.figma = lambda value=None: ui.figma.client(value or "saved")
    data = {"title": "Xe mới", "link": FILE}
    assert "token" in web.post("/projects", data=data).json()["detail"]
    works = web.app.state.figma
    broken = works()
    broken.images = lambda *a: (_ for _ in ()).throw(figma_service.FigmaError("Lỗi", "Thử lại."))
    web.app.state.figma = lambda value=None: broken
    assert web.post("/projects", data=data | {"token": "figd_x"}).status_code == 400
    web.app.state.figma = works
    r = web.post("/projects", data=data | {"token": "figd_x"})  # the failed tries left no project with this name
    assert r.status_code == 200 and r.json()["name"] == "xe_moi" and r.json()["url"].endswith("/cases"), r.text
    text = web.get(r.json()["url"]).text
    assert "dieu_hoa_mac_dinh" in text and "home" in text and "btn_temp_up" in text
    assert web.post("/projects", data={"title": "Chỉ ảnh"}).json()["url"].endswith("/designs")


def test_the_link_of_a_page_takes_its_screens(ui, store):
    listed = ui.figma.client().frames("FILE")
    other = [listed[0] | {"node_id": "7:1", "page": "0:7"}]
    assert start.choose(listed + other, "0:7", [], False)[0] == other
    assert [f["node_id"] for f in start.choose(listed + other, "0:1", [], False)[0]] == ["1:1", "2:1", "3:1"]
    with pytest.raises(UserError, match="không trỏ tới một màn hình"):
        start.choose(listed, "1:2", [], False)
