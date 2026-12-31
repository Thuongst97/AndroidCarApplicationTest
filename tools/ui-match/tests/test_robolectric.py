"""Screens drawn by Robolectric on this computer. Gradle is pretended here; tried with the real one on the app Manual."""
import json
from pathlib import Path

import pytest
from helpers import LAYERS, capture, png, without
from sqlmodel import select
from test_cli import ui  # noqa: F401
from test_runs import said
from test_web import web  # noqa: F401

from ui_match.models import Capture
from ui_match.services import robolectric, runner, workflow
from ui_match.services.process import Done
from ui_match.store import UserError, screens_of

CLASS = "com.example.climate.uimatch.ClimateFigmaTest"


def gradle(calls, layers=LAYERS, report="SUCCESS\t", files=True, code=0, more=""):
    """Leaves behind what the tests would write."""
    def run(argv, **kw):
        calls.append(argv)
        if not (given := next((x for x in argv if x.startswith("-DuiMatch.folder=")), None)):
            return Done(0, b"")  # clean, or the unit tests of the app
        folder = Path(given.partition("=")[2])
        assert not list((folder / "captures").iterdir()), "an older picture must never be judged"
        (folder / "results.txt").write_text(f"{CLASS}#climate_default\t{report}\n{more}", encoding="utf-8")
        if files:
            (folder / "captures/climate_default.png").write_bytes(png(layers))
            (folder / "captures/climate_default.json").write_text(json.dumps(capture(layers)), encoding="utf-8")
        return Done(code, b"e: Climate.kt:3 Unresolved reference" if code else b"")
    return run


def preview(flow, **options):
    run = runner.create_run(flow.s, flow.project, screens_of(flow.s, flow.project.id), source="compose", serial=robolectric.SERIAL)
    calls = []
    runner.Execution(flow.store, run.id, device_factory=None, process=gradle(calls, **options)).execute()
    flow.s.expire_all()
    return run, calls


def test_a_run_without_a_device(flow):
    flow.sync(), flow.gen()
    run, calls = preview(flow)
    assert run.status == "PASS" and run.device == "Robolectric" and len(calls) == 1, "no APK is built"
    assert ":app:testDebugUnitTest" in calls[0] and f"{CLASS}.climate_default" in calls[0]
    assert Path(calls[0][calls[0].index("--init-script") + 1]).is_file()
    folder = flow.root / "app/build/ui-match-robolectric"
    copy = (folder / "src/com/example/climate/uimatch/UiMatchCapture.kt").read_text(encoding="utf-8")
    assert "getExternalFilesDir" not in copy and 'getProperty("ui-match.out")' in copy
    assert "w800dp-h480dp-land-notnight-160dpi" in (folder / "resources/com/example/climate/uimatch/robolectric.properties").read_text(encoding="utf-8")
    run, _ = preview(flow, layers=without("btn_temp_up"))
    rs, findings = flow.result(run)
    assert run.status == "FAIL" and [f.element_id for f in findings if f.check == "presence"] == ["btn_temp_up"]


def test_the_display_is_that_of_the_last_device(flow):
    flow.sync(), flow.gen()
    config = workflow.config_of(flow.project)
    size = lambda: runner.preview_size(flow.store, flow.s, flow.project, config)  # noqa: E731
    assert size() == (800, 480, 160), "of the design"
    flow.run()
    seen = flow.s.exec(select(Capture)).one()
    seen.width_px, seen.height_px, seen.density_dpi = 1200, 720, 240
    flow.s.add(seen)
    flow.s.commit()
    preview(flow)
    assert size() == (1200, 720, 240), "and not that of Robolectric itself"


@pytest.mark.parametrize("options, words", [
    ({"report": "FAILURE\tNo tag"}, "No tag"),
    ({"report": "SKIPPED\t"}, "Kiểm thử không có kết quả"),
    ({"files": False}, "climate_default.png"),
    ({"code": 1}, "Biên dịch không thành công"),
])
def test_what_can_go_wrong(flow, options, words):
    flow.sync(), flow.gen()
    run, _ = preview(flow, **options)
    assert run.status == "ERROR" and words in flow.result(run)[0].error + said(flow, run)


def test_the_generated_tests_must_be_there(flow):
    flow.sync()
    run, calls = preview(flow)
    assert "Chạy ui-match gen" in flow.result(run)[0].error and not calls


def test_code_of_the_tests_that_a_screen_uses_is_copied(flow):
    flow.edit("ui-match/screens.yaml", "    fixture:", "    prepare: com.example.other.openMenu\n    fixture:")
    folder = flow.root / "app/src/androidTest/java/com/example/other"
    (folder / "more").mkdir(parents=True)
    (folder / "Menu.kt").write_text("package com.example.other", encoding="utf-8")
    (folder / "more/NeedsADevice.kt").touch()
    flow.sync(), flow.gen(), preview(flow)
    copied = {p.name for p in (flow.root / "app/build/ui-match-robolectric/src").rglob("*.kt")}
    assert "Menu.kt" in copied and "NeedsADevice.kt" not in copied


def test_a_last_check_without_a_device(flow):
    """It proves the same as on a device, except for the device itself, and the report says so."""
    from ui_match.services import report
    flow.sync(), flow.gen()

    def check():
        run = runner.create_run(flow.s, flow.project, screens_of(flow.s, flow.project.id), source="compose", serial=robolectric.SERIAL, kind="verify")
        calls = []
        runner.Execution(flow.store, run.id, device_factory=None, process=gradle(calls)).execute()
        flow.s.expire_all()
        return run, calls, report.run_view(flow.store, flow.s, run, lambda rs, what: what)
    run, calls, view = check()
    assert run.status == "PASS", run.violations
    assert ":app:clean" in calls[0] and ":app:testDebugUnitTest" in calls[1]
    assert run.evidence["final"] and run.evidence["here"] and view["proof"]["good"] == 1 and view["screens"][0]["can_verify"]
    lines = dict((text, kind) for kind, text in view["proof"]["lines"])
    assert any("Biên dịch sạch" in x and kind == "ok" for x, kind in lines.items()) and any("Robolectric" in x and kind == "warn" for x, kind in lines.items())
    generated = next((flow.root / "app/src/androidTest").rglob("UiMatchCapture.kt"))
    generated.write_text(generated.read_text(encoding="utf-8") + "// easier", encoding="utf-8")
    run, calls, view = check()
    assert run.status == "FAIL" and not calls and "Tệp được sinh đã bị sửa" in run.violations[0]


def test_on_the_command_line(ui, monkeypatch):  # noqa: F811
    from ui_match import cli
    ui("sync"), ui("gen")
    ui.serials = []
    calls = []
    code = cli.main(["run"], serials=lambda: [], execution={"process": gradle(calls)})
    assert code == 0 and len(calls) == 1 and ":app:testDebugUnitTest" in calls[0], "the default, also with --robolectric"
    assert cli.main(["run", "--robolectric"], serials=lambda: ["fake"], execution={"process": gradle(calls)}) == 0
    assert ui("run", "--robolectric", "--device", "x")[0] == 2 and "--robolectric" in ui.err


def test_in_the_web_app(web, tmp_path):  # noqa: F811
    from helpers import make_repo
    p = web.project(repo_dir=str(make_repo(tmp_path / "repo")))
    web.app.state.list_devices = lambda: []
    text = web.get(f"/projects/{p}/run").text
    assert 'name="where" value="here" checked' in text
    web.post(f"/projects/{p}/designs/figma-sync", data={"file_key": "FILE", "node": "1:1", "screen_1:1": "climate_default"})
    r = web.post(f"/projects/{p}/runs", data={"source": "compose", "where": "here", "serial": "fake"})
    web.jobs.wait()
    assert "data-live" not in web.get(f"/runs/{r.json()['run_ids'][0]}").text
    r = web.post(f"/projects/{p}/runs", data={"source": "compose", "where": "here", "kind": "verify"})
    assert r.status_code == 200, "a last check without a device, as in the chat"
    web.jobs.wait()


DOES = """- id: temp_up
  action: Tap +
  expected: 24.0 becomes 24.5
  source: figma
  test: com.example.climate.ClimateScreenTest#tapUp
- id: temp_down
  action: Tap -
  expected: 24.0 becomes 23.5
  source: figma
  test: com.example.climate.ClimateScreenTest#tapDown
- id: later
  action: Hold +
  expected: Goes on
  source: assumed
"""


def with_behaviour(flow):
    flow.sync(), flow.gen()
    folder = flow.root / "app/src/androidTest/java/com/example/climate"
    (folder / "robots").mkdir(parents=True)
    (folder / "ClimateScreenTest.kt").write_text("package com.example.climate\nimport com.example.climate.robots.Robot\nimport org.junit.Test\n", encoding="utf-8")
    (folder / "robots/Robot.kt").write_text("package com.example.climate.robots\n", encoding="utf-8")
    file = flow.root / "ui-match/behaviour/climate_default.yaml"
    file.parent.mkdir()
    file.write_text(DOES, encoding="utf-8")


def test_the_behaviour_tests_run_too(flow):
    with_behaviour(flow)
    test = "com.example.climate.ClimateScreenTest"
    run, calls = preview(flow, more=f"{test}#tapUp\tSUCCESS\t\n{test}#tapDown\tSUCCESS\t\n")
    assert run.status == "PASS" and not run.violations and "Kiểm thử hành vi: 2/2 đạt" in said(flow, run)
    assert f"{test}.tapUp" in calls[0], "the case without a test is no failure"
    folder = flow.root / "app/build/ui-match-robolectric"
    assert {"ClimateScreenTest.kt", "Robot.kt"} <= {p.name for p in (folder / "src").rglob("*.kt")}, "with what it imports"
    assert (folder / "resources/com/example/climate/robolectric.properties").is_file()

    run, _ = preview(flow, more=f"{test}#tapUp\tFAILURE\texpected 24.5\n")
    assert run.status == "FAIL" and flow.result(run)[0].status == "PASS", "the picture is right, the screen is not"
    assert len(run.violations) == 2 and "climate_default/temp_up" in run.violations[0] and "expected 24.5" in run.violations[0]
    from ui_match.services import report
    assert report.run_json(flow.s, run)["violations"] == run.violations
    from test_web import Web
    text = Web(flow.store).get(f"/runs/{run.id}/report").text
    assert "Có kiểm thử hành vi chưa đạt" in text and "Nghiệm thu không đạt" not in text


def test_a_broken_build_is_tried_once(flow):
    with_behaviour(flow)
    flow.edit("ui-match/screens.yaml", "screens:", "screens:\n  - id: climate_other\n    figma_node: '1:1'\n    composable: com.example.climate.ui.ClimateScreen\n    group: Climate")
    from ui_match.services import workflow as w
    w.open_repo(flow.store, flow.s, flow.root)
    flow.s.commit()
    run, calls = preview(flow, code=1)
    assert run.status == "ERROR" and len(calls) == 1 and not run.violations


def test_the_overlay_opens_when_the_run_is_done(flow):
    from test_web import Web
    flow.sync(), flow.gen()
    web = Web(flow.store)  # noqa: F811
    run, _ = preview(flow)
    page = f"/runs/{run.id}/screens/{flow.result(run)[0].id}"
    assert json.dumps({"next": page}) in web.get(f"/runs/{run.id}/events").text
    assert 'data-mode="overlay"' in web.get(page).text
    run, _ = preview(flow, code=1)
    assert '{"next": null}' in web.get(f"/runs/{run.id}/events").text, "the log says what went wrong"


def test_the_result_is_opened_from_the_command_line(ui, monkeypatch, capsys):  # noqa: F811
    from ui_match import cli
    from ui_match.services import review
    ui("sync"), ui("gen")
    opened = []
    monkeypatch.setattr(review, "server", lambda store, project, port, launch: (port + 1, True))
    monkeypatch.setattr(review, "can_open_browser", lambda: True)
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    capsys.readouterr()
    assert cli.main(["run", "--open", "--port", "8100", "--json"], serials=lambda: [], execution={"process": gradle([])}) == 0
    assert opened == ["http://127.0.0.1:8101/runs/1/screens/1"]
    assert json.loads(capsys.readouterr().out)["report_url"] == "http://127.0.0.1:8101/runs/1/report"
