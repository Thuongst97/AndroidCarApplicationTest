"""The end-to-end flow of plan section 0, with a fake designer and a fake device."""
import json

import pytest
from helpers import LAYERS, figma_frame, make_repo, moved, png, without
from sqlmodel import select

from ui_match.models import RunEvent
from ui_match.services import approvals, codegen, pipeline, report, runner, workflow
from ui_match.services.repo import load_config
from ui_match.store import Store, UserError, latest_design

TAGS = "app/src/main/java/com/example/climate/ui/ClimateTags.kt"
TEST = "app/src/androidTest/java/com/example/climate/uimatch/ClimateFigmaTest.kt"
SCREEN = "app/src/main/java/com/example/climate/ui/ClimateScreen.kt"


def verify_person(flow, run):
    """What the Verify button does."""
    d = latest_design(flow.s, flow.screen.id)
    flow.screen.verified = {"spec_hash": d.spec_hash, "by": "An", "at": "2026-01-01T00:00:00Z", "version": d.version, "run_id": run.id}
    workflow.save_approvals(flow.s, flow.project)
    flow.s.commit()


# Generated files ------------------------------------------------------------------------------------------------------

def test_gen_is_repeatable(flow):
    flow.sync()
    assert TAGS in flow.gen()
    assert flow.gen() == []
    tags = (flow.root / TAGS).read_text(encoding="utf-8")
    assert tags.startswith(codegen.HEADER) and 'const val BTN_TEMP_UP = "btn_temp_up"   // Figma 1:3' in tags
    test = (flow.root / TEST).read_text(encoding="utf-8")
    assert "ClimateTheme { ClimateScreen(Fixtures.default) }" in test and 'captureForUiMatch("climate_default")' in test
    assert "import com.example.climate.Fixtures\n" in test


@pytest.mark.parametrize("lines, words", [
    ("  locale: 1", "locale"), ("  font_scale: big", "font_scale"), ("  night: 1", "night"), ('  locale: \'en")\'', "locale")])
def test_wrong_capture_settings_are_refused(tmp_path, lines, words):
    root = make_repo(tmp_path / "repo")
    path = root / "ui-match/screens.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("android:\n", f"android:\n{lines}\n"), encoding="utf-8")
    with pytest.raises(UserError, match=words):
        load_config(root)


def test_captures_can_ignore_the_settings_of_the_device(tmp_path):
    root = make_repo(tmp_path / "repo")
    config = load_config(root)
    assert "DeviceConfigurationOverride" not in codegen.test_file(config, "Climate", config.screens)
    config.locale, config.font_scale, config.night = "vi-VN", 1, True
    text = codegen.test_file(config, "Climate", config.screens)
    assert ('            DeviceConfigurationOverride(DeviceConfigurationOverride.Locales(LocaleList("vi-VN"))) {\n'
            "                DeviceConfigurationOverride(DeviceConfigurationOverride.FontScale(1.0f)) {\n"
            "                    DeviceConfigurationOverride(DeviceConfigurationOverride.DarkMode(true)) {\n"
            "                        Box(") in text


def test_sync_without_a_change_keeps_git_quiet(flow):
    flow.ready()
    before = {p: p.read_bytes() for p in (flow.root / "ui-match").rglob("*") if p.is_file()}
    flow.sync()
    flow.gen()
    assert before == {p: p.read_bytes() for p in (flow.root / "ui-match").rglob("*") if p.is_file()}


def test_renamed_layer_keeps_its_tag(flow):
    flow.ready()
    flow.figma.frames["1:1"]["children"][1]["name"] = "#button_plus"
    flow.sync()
    flow.gen()
    assert '"btn_temp_up"' in (flow.root / TAGS).read_text(encoding="utf-8")


def test_redrawn_layer_takes_the_tag_after_a_person_confirms(flow):
    flow.ready()
    flow.figma.frames["1:1"]["children"][1]["id"] = "9:9"
    flow.sync()
    flow.gen()
    assert flow.status()["needs_confirmation"]
    flow.confirm()
    assert not flow.status()["needs_confirmation"]
    lock = workflow.config_of(flow.project).read_lock()["screens"]["climate_default"]["elements"]
    assert lock["9:9"]["tag"] == "btn_temp_up" and "1:3" not in lock


def test_sync_is_all_or_nothing(flow):
    with pytest.raises(Exception):
        workflow.sync(flow.store, flow.s, flow.project, flow.figma.client(), {"climate_default": "1:1", "other": "7:7"})
    flow.s.rollback()
    assert latest_design(flow.s, flow.screen.id) is None


# States ----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("args, state", [
    ((False, ["a"], None, "h", None), "NEW"), ((True, ["a"], None, "h", None), "PARTIAL"), ((True, [], None, "h", "FAIL"), "IMPLEMENTED"),
    ((True, [], "old", "h", "PASS"), "CHANGED"), ((True, [], "h", "h", "PASS"), "VERIFIED"), ((True, [], "h", "h", None), "VERIFIED"),
    ((True, [], "h", "h", "FAIL"), "IMPLEMENTED"),
])
def test_classify(args, state):
    assert pipeline.classify(*args) == state


def test_next_steps_of_an_implemented_screen(flow):
    flow.sync(), flow.gen()
    assert flow.status()["next_step"] == "run", "the mapping can wait until there is a picture"
    flow.run()
    assert flow.status()["next_step"] == "confirm_mapping"
    flow.confirm()
    flow.edit(SCREEN, "Box(", "Box( ")
    assert (flow.status()["state"], flow.status()["next_step"]) == ("IMPLEMENTED", "run")
    flow.run()
    assert flow.status()["next_step"] == "review"


def test_a_tag_that_is_only_declared_does_not_count(flow):
    flow.edit(SCREEN, "Button(Modifier.testTag(ClimateTags.BTN_TEMP_DOWN))", "")
    flow.ready()
    status = flow.status()
    assert (status["state"], status["missing_tags"], status["next_step"]) == ("PARTIAL", ["btn_temp_down"], "implement")


def test_changed_code_makes_an_old_result_worthless(flow):
    flow.ready().run()
    flow.edit(SCREEN, "Box(", "Box( ")
    assert flow.status()["next_step"] == "run"


# Four cases of phase 4 -----------------------------------------------------------------------------------------------------

def test_new_screen_fails_first_and_passes_after_implementing(store, tmp_path):
    from conftest import Flow
    flow = Flow(store, make_repo(tmp_path / "new", implemented=False)).ready()
    status = flow.status()
    assert (status["state"], status["next_step"], len(status["missing_tags"])) == ("NEW", "implement", 4)
    (flow.root / SCREEN).write_text("package com.example.climate.ui\n\n@Composable\nfun ClimateScreen(state: ClimateState) {\n}\n", encoding="utf-8")
    flow.device.layers = []
    run = flow.run()
    rs, findings = flow.result(run)
    assert run.status == "FAIL" and {f.check for f in findings} == {"presence"}, "it fails because components are missing"
    from helpers import SCREEN_KT
    (flow.root / SCREEN).write_text(SCREEN_KT, encoding="utf-8")
    flow.device.layers = LAYERS
    assert flow.run(fix_round=1).status == "PASS"
    assert pipeline.fix_rounds(flow.s, flow.screen) == [4, 0]
    assert flow.run(kind="verify").status == "PASS"


def test_implemented_screen_gives_a_report_without_touching_the_ui(flow):
    before = (flow.root / SCREEN).read_bytes()
    flow.device.layers = without("btn_temp_up")
    run = flow.ready().run()
    data = report.run_json(flow.s, run)
    assert (run.status, data["result"]) == ("FAIL", "FAIL")
    finding = data["screens"][0]["findings"][0]
    assert finding == {"screen_id": "climate_default", "element_id": "btn_temp_up", "check": "presence", "severity": "high",
                       "expected": "có", "actual": "không có", "unit": None, "status": "open"}
    assert (flow.root / SCREEN).read_bytes() == before


def test_designer_changes_one_button(flow):
    run = flow.ready().run(kind="verify")
    assert run.status == "PASS"
    verify_person(flow, run)
    assert flow.status()["next_step"] == "done"
    layers = moved("btn_temp_up", w=24)
    flow.figma.frames["1:1"], flow.figma.images["1:1"] = figma_frame(layers), png(layers)
    flow.sync()
    flow.gen()
    status = flow.status()
    assert (status["state"], status["next_step"], status["needs_confirmation"]) == ("CHANGED", "implement", False)
    config = workflow.config_of(flow.project)
    assert pipeline.changes(flow.store, flow.s, flow.screen, codegen.read_spec(config, "climate_default"), config.read_lock()) == \
        [{"element_id": "btn_temp_up", "change": "w", "from": 96, "to": 120}]


def test_verify_passes_when_nobody_cheated(flow):
    run = flow.ready().run(kind="verify")
    assert run.status == "PASS" and run.violations == []
    assert any(":app:clean" in c for c in flow.calls)
    assert flow.device.installed


@pytest.mark.parametrize("cheat, words", [
    (lambda f: f.edit(TEST, "rule.captureForUiMatch", "// rule.captureForUiMatch"), "Tệp được sinh đã bị sửa"),
    (lambda f: f.edit(TAGS, "btn_temp_up", "btn_up"), "Tệp được sinh đã bị sửa"),
    (lambda f: f.edit("ui-match/specs/climate_default.json", '"w": 96', '"w": 90'), "Thông số của climate_default"),
    (lambda f: f.edit("ui-match/ui-match.lock.json", '"required": true', '"required": false'), "lock.json"),
    (lambda f: f.edit("ui-match/approvals.json", '"position_dp": 2.0', '"position_dp": 50.0'), "approvals.json"),
    (lambda f: setattr(f.project, "thresholds", {**f.project.thresholds, "position_dp": 50.0}), "Ngưỡng"),
    (lambda f: setattr(f.screen, "masks", [{"x": 0, "y": 0, "w": 800, "h": 480}]), "Vùng che"),
    (lambda f: setattr(f.screen, "mapping", {k: {**v, "ignored": True} for k, v in f.screen.mapping.items()}), "phần ghép"),
])
def test_verify_fails_after_any_cheat(flow, cheat, words):
    flow.ready()
    cheat(flow)
    flow.s.commit()
    run = flow.run(kind="verify")
    assert run.status == "FAIL"
    assert any(words in v for v in run.violations), run.violations


def test_verify_fails_when_an_existing_test_fails_or_disappears(flow):
    flow.device.existing = ["com.example.A#one", "com.example.A#two"]
    assert flow.ready().run(kind="verify").status == "PASS"
    flow.device.failing = {"com.example.A#one"}
    assert flow.run(kind="verify").status == "FAIL"
    flow.device.failing, flow.device.existing = set(), ["com.example.A#one"]
    run = flow.run(kind="verify")
    assert run.status == "FAIL" and "com.example.A#two" in run.violations[0]


def test_verify_notices_an_edit_while_it_runs(flow):
    flow.ready()
    install = flow.device.install
    flow.device.install = lambda apk: (install(apk), (flow.root / TEST).write_text("// nothing", encoding="utf-8"))
    run = flow.run(kind="verify")
    assert run.status == "FAIL" and "Tệp được sinh đã bị sửa" in run.violations[0]


def test_gen_does_not_hide_an_edited_lock(flow):
    flow.ready()
    flow.edit("ui-match/ui-match.lock.json", '"required": true', '"required": false')
    with pytest.raises(UserError):
        flow.gen()


def test_another_machine_reads_the_approvals_from_git(flow, tmp_path):
    from conftest import Flow
    flow.ready()
    other = Flow(Store(tmp_path / "other"), flow.root)
    assert other.status()["next_step"] == "run"
    assert other.run(kind="verify").status == "PASS"


# Runs ------------------------------------------------------------------------------------------------------------------------

def test_a_broken_test_is_an_error(flow):
    flow.device.broken = {"climate_default"}
    run = flow.ready().run()
    rs, _ = flow.result(run)
    assert run.status == "ERROR" and "IllegalStateException" in rs.error


def test_an_interrupted_test_runs_once_more(flow):
    from ui_match.services.device import TestRun
    flow.ready()
    real, left = flow.device.instrument, [TestRun({}, "Input dispatching timed out")]
    flow.device.instrument = lambda *a, **k: left.pop() if left else real(*a, **k)
    assert flow.run().status == "PASS"
    flow.device.instrument = lambda *a, **k: TestRun({}, "Process crashed.")
    run = flow.run()
    assert run.status == "ERROR" and "Process crashed." in flow.result(run)[0].error


def test_an_apk_older_than_the_code_is_built_again(flow):
    import os
    apk = flow.root / "app/build/outputs/apk/debug/app.apk"
    flow.ready()

    def log(run):
        return "\n".join(e.message for e in flow.s.exec(select(RunEvent).where(RunEvent.run_id == run.id)))

    assert flow.run(build=False).status == "PASS"
    os.utime(apk, (1, 1))
    run = flow.run(build=False)
    assert run.status == "PASS" and "cũ hơn mã" in log(run) and "assembleDebugAndroidTest" in log(run)
    apk.unlink()  # and a build that makes no APK is an error
    run = flow.run(build=False)
    assert run.status == "ERROR" and "không có APK" in flow.result(run)[0].error


def test_review_and_carry_over(flow):
    flow.device.layers = moved("btn_temp_up", x=20)
    run = flow.ready().run()
    _, (f,) = flow.result(run)
    with pytest.raises(UserError):
        runner.review(flow.s, f, "accepted", "An", "")
    runner.review(flow.s, f, "accepted", "An", "Người thiết kế đồng ý")
    flow.s.commit()
    assert flow.s.get(type(run), run.id).status == "PASS"

    again = flow.run()
    _, (f,) = flow.result(again)
    assert (again.status, f.status, f.is_new) == ("PASS", "accepted", False)

    flow.device.layers = moved("btn_temp_up", x=24)
    worse = flow.run()
    _, (f,) = flow.result(worse)
    assert (worse.status, f.status) == ("FAIL", "open") and "đã đổi" in f.note


def test_masks_and_ignored_elements_leave_the_score(flow):
    flow.device.layers = without("btn_temp_up")
    flow.sync()
    flow.gen()
    flow.confirm(masks=[{"x": 390, "y": 190, "w": 120, "h": 120}])
    assert flow.run().status == "PASS"


def test_history_shows_what_was_fixed(flow):
    flow.device.layers = without("btn_temp_up")
    flow.ready().run()
    flow.device.layers = moved("panel", x=20)
    view = report.run_view(flow.store, flow.s, flow.run(), lambda rs, what: "")
    names = {k: [(x["element_id"], x["check_text"]) for x in v] for k, v in view["changes"].items()}
    assert names == {"new": [("panel", "vị trí x")], "remaining": [], "fixed": [("btn_temp_up", "có mặt")]}


def test_html_report_is_one_file(flow):
    flow.device.layers = without("btn_temp_up")
    html = report.standalone_html(flow.store, flow.s, flow.ready().run())
    assert "data:image/png;base64," in html and "btn_temp_up" in html
    import re
    assert not re.search(r'(?:src|href)="(?!data:|#|https://www\.figma\.com/)', html)


def test_report_groups_findings_by_severity(flow):
    flow.device.layers = [x for x in moved("btn_temp_up", x=3) if x[0] != "panel"]
    html = report.standalone_html(flow.store, flow.s, flow.ready().run())
    assert 'data-key="climate_default-high" open' in html
    assert 'data-key="climate_default-low" >' in html
    assert "climate_default-medium" not in html, "an empty group is not shown"


def test_approvals_file(flow):
    flow.ready()
    data = json.loads((flow.root / "ui-match/approvals.json").read_text(encoding="utf-8"))
    assert set(data) == {"schema_version", "settings", "screens", "approved", "verified"}
    assert approvals.unapproved(flow.project, [flow.screen]) == []


def test_a_verify_says_how_far_the_existing_tests_are(flow):
    from ui_match.routes.runs import progress_of
    run = flow.ready().run("verify")
    flow.s.refresh(run)
    assert run.status == "PASS" and run.tests_total == 1 and run.test_now is not None
    assert progress_of(run, [{"result": "PASS"}], 1)["percent"] == 100
    run.finished = run.tests_done = run.tests_total = None
    assert progress_of(run, [{"result": "PASS"}], 100) == {"percent": 1, "text": "Bước 1/2: đã so 1/1 màn hình", "now": ""}
    run.tests_done, run.tests_total, run.test_now = 34, 103, "HomeTest.opens"
    assert progress_of(run, [{"result": "PASS"}], 0) == {"percent": 34, "text": "Bước 2/2: đang chạy kiểm thử có sẵn của ứng dụng, xong 34/103", "now": "HomeTest.opens"}


def test_a_verify_stops_early_after_an_error(flow):
    flow.ready()
    flow.device.broken = {"climate_default"}
    run = flow.run("verify")
    assert run.status == "ERROR" and run.tests_done is None


def test_the_report_has_one_line_for_each_cause(flow):
    flow.device.layers = [(n, (x + 12 if n.startswith("btn") else x, y, w, h), t, i) for n, (x, y, w, h), t, i in LAYERS]
    run = flow.ready().run()
    view = report.run_view(flow.store, flow.s, run, lambda rs, what: "")["screens"][0]
    assert [(c["kind"], c["elements"], c["severity"]) for c in view["causes"]] == [("together", ["btn_temp_up", "btn_temp_down"], "high")]
    assert "2 phần tử lệch giống nhau" in report.standalone_html(flow.store, flow.s, run)
    data = report.run_json(flow.s, run)["screens"][0]
    assert data["causes"] == [{"kind": "together", "elements": ["btn_temp_up", "btn_temp_down"], "checks": ["x"]}]
    assert len(data["findings"]) == 2, "the findings themselves are all there"
