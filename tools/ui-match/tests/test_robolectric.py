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


def gradle(calls, layers=LAYERS, report="SUCCESS\t", files=True, code=0):
    """Leaves behind what the tests would write."""
    def run(argv, **kw):
        calls.append(argv)
        folder = Path(next(x for x in argv if x.startswith("-DuiMatch.folder=")).partition("=")[2])
        assert not list((folder / "captures").iterdir()), "an older picture must never be judged"
        (folder / "results.txt").write_text(f"{CLASS}#climate_default\t{report}\n", encoding="utf-8")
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
    ({"report": "SKIPPED\t"}, "Test không có kết quả"),
    ({"files": False}, "climate_default.png"),
    ({"code": 1}, "Build không thành công"),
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


def test_it_never_verifies(flow):
    flow.sync()
    with pytest.raises(UserError, match="Verify cần device thật"):
        runner.create_run(flow.s, flow.project, screens_of(flow.s, flow.project.id), source="compose", serial=robolectric.SERIAL, kind="verify")


def test_on_the_command_line(ui, monkeypatch):  # noqa: F811
    from ui_match import cli
    ui("sync"), ui("gen")
    ui.serials = []
    calls = []
    code = cli.main(["run", "--robolectric"], serials=lambda: [], execution={"process": gradle(calls)})
    assert code == 0 and len(calls) == 1
    assert ui("run", "--robolectric", "--device", "x")[0] == 2 and "--robolectric" in ui.err


def test_in_the_web_app(web, tmp_path):  # noqa: F811
    from helpers import make_repo
    p = web.project(repo_dir=str(make_repo(tmp_path / "repo")))
    web.app.state.list_devices = lambda: []
    text = web.get(f"/projects/{p}/run").text
    assert 'value="robolectric" checked' in text
    web.post(f"/projects/{p}/designs/figma-sync", data={"file_key": "FILE", "node": "1:1", "screen_1:1": "climate_default"})
    r = web.post(f"/projects/{p}/runs", data={"source": "compose", "serial": "robolectric"})
    web.jobs.wait()
    assert "data-live" not in web.get(f"/runs/{r.json()['run_ids'][0]}").text
