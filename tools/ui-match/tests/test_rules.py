"""What UI Match refuses, and what it says then."""
import json
from types import SimpleNamespace

import httpx
import keyring.errors
import pytest
from helpers import LAYERS, YAML, FakeFigma, capture, figma_frame, make_repo, png

from ui_match import views
from ui_match.services import cases, codegen, figma, matching, progress, runner, setup, start, token, workflow
from ui_match.services import devices as book
from ui_match.services.repo import load_config
from ui_match.store import Store, UserError, add_capture, check_png, create_project, default_data_dir, parse_capture, parse_spec, screen_named


def spec(**change):
    return {**figma.to_spec(figma_frame(), "climate_default", "FILE", "dp", None), **change}


# Files that come from outside --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("change, words", [
    ({"frame": None}, "thiếu khung"),
    ({"frame": {"w": 0, "h": 480, "unit": "dp"}}, "thiếu khung"),
    ({"elements": [{"id": "a"}]}, "thành phần thứ 1"),
    ({"elements": [{"id": "a", "bounds_dp": dict(x=0, y=0, w=1, h=1)}] * 2}, "bị trùng"),
    ({"elements": [{"id": "a", "bounds_dp": dict(x=0, y=0, w=1, h=1), "text_style": {"color": "red"}}]}, "#RRGGBB"),
])
def test_a_wrong_spec(change, words):
    with pytest.raises(UserError, match=words):
        parse_spec(json.dumps(spec(**change)))


def test_a_wrong_capture():
    for text, words in (("{", "không phải JSON"), (json.dumps({**capture(), "display": {}}), "thiếu display"), (json.dumps(capture(screen="other")), "của màn hình")):
        with pytest.raises(UserError, match=words):
            parse_capture(text, "climate_default")


def test_a_wrong_picture(monkeypatch, store):
    from ui_match import store as module
    with pytest.raises(UserError):
        check_png(b"GIF89a")
    monkeypatch.setattr(module, "MAX_PIXELS", 100)
    with pytest.raises(UserError, match="quá nhiều điểm ảnh"):
        check_png(png())
    monkeypatch.setattr(module, "MAX_UPLOAD", 100)
    with pytest.raises(UserError, match="20 MB"):
        check_png(png())


def test_names_of_projects_and_screens(store):
    with store.session() as s:
        create_project(s, "avn")
        for name, words in (("AVN 1", "chữ thường"), ("avn", "Đã có dự án")):
            with pytest.raises(UserError, match=words):
                create_project(s, name)
        with pytest.raises(UserError, match="Không có màn hình"):
            screen_named(s, 1, "home")


def test_a_capture_must_have_the_size_it_says(flow):
    with pytest.raises(UserError, match="nhưng JSON ghi"):
        add_capture(flow.store, flow.s, flow.screen, png(size=(400, 240)), capture())


def test_where_the_data_is(monkeypatch, tmp_path):
    from ui_match import store as module
    monkeypatch.delenv("UI_MATCH_DATA", raising=False)
    assert default_data_dir().name == "data", "next to the source"
    monkeypatch.setattr(module, "__file__", str(tmp_path / "site-packages/ui_match/store.py"))
    monkeypatch.setattr(module.Path, "home", lambda: tmp_path)
    assert default_data_dir() == tmp_path / ".ui-match", "an update of the package must not delete it"


def test_a_database_of_an_older_version_gets_the_new_columns(tmp_path):
    store = Store(tmp_path)
    with store.engine.begin() as c:
        c.exec_driver_sql("ALTER TABLE project DROP COLUMN device")
        c.exec_driver_sql("ALTER TABLE run DROP COLUMN test_now")
        c.exec_driver_sql("ALTER TABLE run DROP COLUMN evidence")
        c.exec_driver_sql("ALTER TABLE chat DROP COLUMN auto")
    store.engine.dispose()
    with Store(tmp_path).session() as s:
        assert create_project(s, "avn").device is None


# screens.yaml ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("old, new, words", [
    ("project: climate", "project: [", "sai cú pháp"),
    ('module: ":app"', 'module: ":app"\n  main_source: ../other', "trong kho mã"),
    ("    composable:", "    component: 1\n    composable:", "component phải là"),
    ("  theme:", "  unit_tests: app\n  theme:", "unit_tests phải là"),
    ("screens:\n", 'screens:\n  - id: climate_default\n    figma_node: "1:2"\n    composable: com.example.climate.ui.ClimateScreen\n', "bị trùng"),
])
def test_mistakes_in_screens_yaml(tmp_path, old, new, words):
    root = make_repo(tmp_path / "repo")
    assert old in YAML
    (root / "ui-match/screens.yaml").write_text(YAML.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(UserError, match=words):
        load_config(root)


def test_no_screens_yaml(tmp_path):
    with pytest.raises(UserError, match="Không có tệp"):
        load_config(tmp_path)


# Generated files ------------------------------------------------------------------------------------------------------------

def test_layers_with_the_same_name_get_their_own_tags():
    layers = [("btn", (0, 0, 10, 10), None, "1:2"), ("btn-a", (0, 20, 10, 10), None, "1:3"), ("btn_a", (0, 40, 10, 10), None, "1:4")]
    lock = codegen.update_lock({"screens": {}}, "home", figma.to_spec(figma_frame(layers), "home", "F", "dp", None))
    tags = [e["tag"] for e in lock["screens"]["home"]["elements"].values()]
    assert len(set(tags)) == 3


def test_a_function_that_prepares_the_test_is_imported(flow):
    flow.edit("ui-match/screens.yaml", "    fixture:", "    prepare: com.example.other.openMenu\n    fixture:")
    flow.sync()
    flow.gen()
    test = next(flow.root.rglob("ClimateFigmaTest.kt")).read_text(encoding="utf-8")
    assert "import com.example.other.openMenu" in test and "rule.openMenu()" in test


def test_nothing_can_be_generated_before_a_sync(flow):
    with pytest.raises(UserError, match="Chạy ui-match sync trước"):
        flow.gen()


def test_the_same_screen_name_in_two_packages(flow):
    flow.edit("ui-match/screens.yaml", "screens:\n", 'screens:\n  - id: other\n    figma_node: "1:9"\n    composable: com.example.other.ClimateScreen\n')
    flow.figma.frames["1:9"] = figma_frame(node_id="1:9")
    flow.figma.images["1:9"] = png()
    workflow.open_repo(flow.store, flow.s, flow.root)
    workflow.sync(flow.store, flow.s, flow.project, flow.figma.client(), {"climate_default": "1:1", "other": "1:9"})
    with pytest.raises(UserError, match="Đổi tên một composable"):
        flow.gen()


def test_an_empty_behaviour_file(flow):
    config = load_config(flow.root)
    file = config.dir / "behaviour/climate_default.yaml"
    file.parent.mkdir(exist_ok=True)
    file.write_text("# nothing yet\n", encoding="utf-8")
    assert cases.behaviour(config, "climate_default") == []


# Projects and repositories ------------------------------------------------------------------------------------------------------

def test_a_project_belongs_to_one_repository(flow, tmp_path):
    with pytest.raises(UserError, match="đang gắn với kho mã khác"):
        workflow.open_repo(flow.store, flow.s, make_repo(tmp_path / "copy"))


def test_a_folder_that_was_moved_keeps_its_project(flow, tmp_path):
    flow.root.rename(tmp_path / "moved")
    assert workflow.open_repo(flow.store, flow.s, tmp_path / "moved").id == flow.project.id


def test_two_apps_in_folders_of_the_same_name(tmp_path):
    from test_exported import new_app
    from ui_match.services import start
    for n in ("a", "b", "c"):
        (tmp_path / n).mkdir()
    known = {}
    for n in ("a", "b", "c"):
        config, _ = start.declare(new_app(tmp_path / n), "FILE", [], None, known)
        known[config.project] = str(config.root)
    assert list(known) == ["app", "app_2", "app_3"]


def test_what_a_sync_needs(flow, store):
    with pytest.raises(UserError, match="Chưa chọn khung"):
        workflow.sync(flow.store, flow.s, flow.project, flow.figma.client(), {})
    alone = create_project(flow.s, "alone")
    with pytest.raises(UserError, match="chưa có liên kết"):
        workflow.sync(flow.store, flow.s, alone, flow.figma.client(), {"a": "1:1"})
    with pytest.raises(UserError, match="chưa gắn với kho mã"):
        workflow.gen(flow.s, alone)
    screen = screen_named(flow.s, alone.id, "home", create=True)
    from ui_match.services import cases
    assert workflow.review_cases(flow.store, flow.s, alone, screen, "An", {}, cases.content_hash([])), "also without a repository"


@pytest.mark.parametrize("build, words", [
    (None, "Không thấy build.gradle"), ("android { }", "Không đọc được applicationId"),
])
def test_an_app_that_cannot_be_read(tmp_path, build, words):
    (tmp_path / "settings.gradle").write_text('include ":app"', encoding="utf-8")
    (tmp_path / "app").mkdir()
    if build:
        (tmp_path / "app/build.gradle").write_text(build, encoding="utf-8")
    with pytest.raises(UserError, match=words):
        start.new_config(tmp_path, "FILE", ":app")


def test_an_app_written_in_kotlin_folders(tmp_path):
    (tmp_path / "settings.gradle").write_text('include ":app"', encoding="utf-8")
    for folder in ("app/src/main/kotlin", "app/src/androidTest/kotlin"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "app/build.gradle.kts").write_text('android { defaultConfig {\n applicationId = "com.a.b"\n } }', encoding="utf-8")
    _, text = start.new_config(tmp_path, "FILE", ":app")
    assert "app/src/main/kotlin" in text and "app/src/androidTest/kotlin" in text


def test_frames_to_choose_from():
    frames = [{"node_id": "1:1", "name": "Climate", "type": "FRAME", "page": "0:1"}]
    with pytest.raises(UserError, match="không phải khung màn hình"):
        start.choose(frames, None, ["9:9"], False)
    with pytest.raises(UserError, match="không có khung nào"):
        start.choose([{**frames[0], "type": "COMPONENT"}], None, [], True)


# Figma ----------------------------------------------------------------------------------------------------------------------------

def test_no_connection_to_figma():
    def broken(request):
        raise httpx.ConnectError("no route")
    client = figma.FigmaClient("t", transport=httpx.MockTransport(broken), sleep=lambda _: None)
    with pytest.raises(figma.FigmaError, match="Không kết nối được") as e:
        client.frames("FILE")
    assert "ConnectError" in e.value.help_text


def test_pictures_that_figma_does_not_give(monkeypatch):
    fake = FakeFigma()
    answer = fake.handle

    def no_link(request):
        return httpx.Response(200, json={"images": {"1:1": None}}) if "/images/" in request.url.path else answer(request)
    with pytest.raises(figma.FigmaError, match="không xuất được ảnh"):
        figma.FigmaClient("t", transport=httpx.MockTransport(no_link), sleep=lambda _: None).images("FILE", ["1:1"], 1)

    def no_file(request):
        return httpx.Response(500) if request.url.host != "api.figma.com" else answer(request)
    with pytest.raises(figma.FigmaError, match="Không tải được ảnh"):
        figma.FigmaClient("t", transport=httpx.MockTransport(no_file), sleep=lambda _: None).images("FILE", ["1:1"], 1)


def test_sections_and_variants_are_searched_too():
    box = {"x": 0, "y": 0, "width": 10, "height": 10}
    page = {"id": "0:1", "type": "CANVAS", "children": [
        {"type": "SECTION", "id": "2:1", "name": "S", "children": [{"type": "FRAME", "id": "2:2", "name": "Home", "absoluteBoundingBox": box}]},
        {"type": "COMPONENT_SET", "id": "3:1", "name": "Button", "children": [{"type": "COMPONENT", "id": "3:2", "name": "State=Pressed", "absoluteBoundingBox": box}]},
        {"type": "TEXT", "id": "4:1", "name": "note"}]}
    client = figma.FigmaClient("t", transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"document": {"children": [page]}})), sleep=lambda _: None)
    assert [(f["name"], f["node_id"]) for f in client.frames("FILE")] == [("Home", "2:2"), ("Button / State=Pressed", "3:2")]


def test_how_long_figma_wants_us_to_wait():
    assert figma._seconds("Wed, 21 Oct 2026 07:28:00 GMT") == figma.MAX_WAIT_S and figma._seconds("5") == 5
    assert figma._duration(60) == "60 giây" and "60" not in figma._duration(7200)


def test_frames_that_cannot_be_used():
    with pytest.raises(figma.FigmaError, match="cần mật độ"):
        figma.to_spec(figma_frame(), "s", "F", "px", None)
    with pytest.raises(figma.FigmaError, match="đang bị ẩn"):
        figma.to_spec({**figma_frame(), "visible": False}, "s", "F", "dp", None)


def test_gradients_have_no_color_and_corners_can_differ():
    frame = figma_frame()
    frame["children"][0] |= {"fills": [{"type": "GRADIENT_LINEAR"}], "rectangleCornerRadii": [8, 8, 0, 0]}
    frame["children"][3]["fills"] = [{"type": "GRADIENT_LINEAR"}]
    e = {x["id"]: x for x in figma.to_spec(frame, "s", "F", "dp", None)["elements"]}
    assert e["panel"]["radius_dp"] == [8, 8, 0, 0] and e["label_temp"]["text_style"].get("color") is None


# Small things ------------------------------------------------------------------------------------------------------------------------

def test_the_token_of_the_environment_wins(monkeypatch, store):
    token.save(store, "figd_saved")
    monkeypatch.setenv("FIGMA_TOKEN", "figd_env")
    assert token.get(store) == "figd_env" and "FIGMA_TOKEN" in token.where()


def test_a_machine_without_a_keyring(monkeypatch, store):
    def no_keyring(*a):
        raise keyring.errors.NoKeyringError
    monkeypatch.setattr(token.keyring, "get_password", no_keyring)
    assert token.get(store) is None


def test_the_doctor_explains_a_broken_repository(tmp_path, store, monkeypatch):
    def rows(root, serials=lambda: ["a"]):
        return {r["check"]: r for r in setup.doctor(root, serials, store)}

    def no_adb():
        raise setup.device.DeviceError("Không tìm thấy adb")
    root = make_repo(tmp_path / "repo")
    for name in ("gradlew", "gradlew.bat"):
        (root / name).touch()
    assert rows(root, no_adb)["device"] == {"check": "device", "ok": False, "detail": "Không tìm thấy adb"}
    (root / "app").rename(root / "gone")
    assert "mô-đun :app" in rows(root)["repo"]["detail"]
    (root / "ui-match/screens.yaml").write_text("project: [", encoding="utf-8")
    assert "sai cú pháp" in rows(root)["repo"]["detail"]


def test_the_page_hears_how_long_figma_waits():
    with progress.track("page-key-2"):
        progress.report("read")
        progress.waiting(12)
        assert progress.of("page-key-2")["wait_s"] == 12


def test_kinds_of_connections():
    assert [book.link(x) for x in ("emulator-5554", "10.0.0.5:5555", "adb-1._adb-tls-connect._tcp", "R5CT20")] == ["Emulator", "Mạng", "Mạng", "USB"]


def test_what_lies_outside_of_the_picture_is_not_drawn():
    assert views.box({"x": 900, "y": 0, "w": 10, "h": 10}, 800, 480) is None


def test_the_same_text_in_two_known_places_is_not_a_pair():
    def e(id, y, text=None, w=100):
        return {"id": id, "text": text, "bounds_dp": {"x": 0, "y": y, "w": w, "h": 40}, "text_style": None}
    pairs, _ = matching.match([e("card_a", 0), e("a", 5, "Open", 50), e("lost", 90, "Nowhere", 50)], [e("card_a", 200), e("card_b", 0), e("b", 5, "Open", 50)])
    assert {p.design["id"]: bool(p.capture) for p in pairs}["lost"] is False


def test_a_region_is_known_by_its_place():
    def region(x, status="open", **more):
        return SimpleNamespace(screen="a", check="region", element_id=f"r{x}", device_bounds={"x": x, "y": 0, "w": 100, "h": 100}, status=status, **more)
    assert runner.same_finding(region(0), region(10)) and not runner.same_finding(region(0), region(90))
    assert not runner._close("a", "b", 1) and runner._close("a", "a", 0)


