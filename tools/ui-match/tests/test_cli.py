import json

import pytest
from helpers import FakeDevice, FakeFigma, fake_process, make_repo, without

from ui_match import cli
from ui_match.services import workflow
from ui_match.store import Store, screens_of


@pytest.fixture
def ui(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path / "repo")
    monkeypatch.chdir(root / "app")  # found from any folder of the repository
    monkeypatch.setenv("UI_MATCH_DATA", str(tmp_path / "data"))
    figma, device = FakeFigma(), FakeDevice()

    def call(*argv):
        code = cli.main(list(argv), figma_client=figma.client, serials=lambda: call.serials,
                        execution={"device_factory": device, "process": fake_process(call.calls)})
        out = capsys.readouterr()
        call.err = out.err
        return code, json.loads(out.out) if "--json" in argv and out.out else out.out
    call.serials, call.calls = ["fake"], []
    call.device, call.root, call.data = device, root, tmp_path / "data"
    return call


def confirm(ui):
    store = Store(ui.data)
    with store.session() as s:
        project = workflow.open_repo(store, s, ui.root)
        screen = screens_of(s, project.id)[0]
        spec = workflow.screen_design(store, project, workflow.latest_design(s, screen.id))
        workflow.confirm_mapping(s, project, screen, "An", [
            {"design_id": e["id"], "capture_id": e["id"], "required": True, "ignored": False, "dynamic": False} for e in spec["elements"]], [])
        s.commit()


def test_the_whole_flow_and_its_exit_codes(ui, tmp_path):
    assert ui("sync", "--project", "climate")[0] == 0
    assert ui("gen")[0] == 0
    code, status = ui("status", "--json")
    assert code == 0 and status == {"schema_version": 1, "screens": [
        {"screen_id": "climate_default", "state": "IMPLEMENTED", "missing_tags": [], "needs_confirmation": True, "next_step": "run"}]}
    confirm(ui)
    code, data = ui("run", "--on-device", "--build", "--json", "--out", str(tmp_path / "report"))
    assert code == 0 and data["result"] == "PASS" and data["report_url"].startswith("http://127.0.0.1:8000/runs/")
    assert (tmp_path / "report/report.html").is_file() and json.loads((tmp_path / "report/report.json").read_text(encoding="utf-8")) == data
    ui.device.layers = without("btn_temp_up")
    assert ui("run", "--on-device", "--build", "--fix-round", "1")[0] == 1
    assert ui("run", "--on-device", "--build", "--fix-round", "2")[0] == 1
    assert "không giảm lỗi" in ui.err
    ui.device.broken = {"climate_default"}
    assert ui("run", "--on-device", "--build")[0] == 2
    ui.device.broken, ui.device.layers = set(), FakeDevice().layers
    assert ui("verify")[0] == 0


def test_mistakes_are_errors(ui):
    assert ui("run", "--device", "other")[0] == 2
    assert ui("status", "--screen", "nope")[0] == 2
    assert ui("status", "--project", "unknown")[0] == 2
    with pytest.raises(SystemExit) as e:
        ui("run", "--on-device", "--build", "--fix-round", "4")
    assert e.value.code == 2


def test_several_devices_share_one_build(ui, tmp_path):
    ui("sync"), ui("gen"), confirm(ui)
    ui.serials = ["A1", "192.168.0.5:5555"]
    assert ui("run", "--on-device", "--build")[0] == 2, "which device has to be said"
    code, data = ui("run", "--build", "--all-devices", "--json", "--out", str(tmp_path / "report"))
    assert (code, data["result"], [r["device"] for r in data["runs"]]) == (0, "PASS", ui.serials)
    assert data["report_url"].endswith(f"/batches/{data['runs'][0]['run_id']}")
    assert len(ui.calls) == 1, "built once"
    assert (tmp_path / "report/192.168.0.5_5555/report.html").is_file()
    code, data = ui("run", "--build", "--device", "A1", "--json")
    assert code == 0 and "runs" not in data, "one device keeps the documented format"
    ui.device.layers = without("panel")
    assert ui("verify", "--all-devices")[0] == 1


def test_a_failed_build_stops_every_device(ui, monkeypatch):
    from ui_match.services import runner
    from ui_match.store import UserError
    ui("sync"), ui("gen"), confirm(ui)
    ui.serials, tries = ["A1", "B2"], []

    def broken(self, config, clean):
        tries.append(1)
        raise UserError("Biên dịch không thành công. Xem nhật ký của lần chạy.")
    monkeypatch.setattr(runner.Execution, "_build", broken)
    assert ui("run", "--build", "--all-devices")[0] == 2
    assert len(tries) == 1


def test_no_command_can_loosen_anything():
    text = cli.parser().format_help()
    for name in ("threshold", "mask", "accept", "approve", "confirm"):
        assert name not in text
