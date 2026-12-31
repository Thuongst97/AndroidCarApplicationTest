"""The command line where test_cli.py and test_setup.py do not come: several devices, the server, a person at the keyboard."""
import io
import sys
from types import SimpleNamespace

import pytest
from test_cli import confirm, ui  # noqa: F401

from ui_match import cli
from ui_match.services import setup, token
from ui_match.store import Store, UserError

LINK = "https://www.figma.com/design/FILE/Climate?node-id=1-1"


def test_several_devices_at_once(ui, tmp_path):
    ui("sync"), ui("gen"), ui("run", "--on-device", "--build")
    confirm(ui)
    ui.serials = ["10.0.0.5:5555", "B2"]
    code, data = ui("run", "--build", "--all-devices", "--json", "--out", str(tmp_path / "out"))
    assert code == 0 and [r["device"] for r in data["runs"]] == ui.serials and "/batches/" in data["report_url"]
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["10.0.0.5_5555", "B2"]
    assert "[B2]" in ui("run", "--all-devices")[1]


def test_which_devices_are_taken():
    pick = cli.pick_devices
    assert pick(["a", "a"], False, ["a", "b"]) == ["a"] and pick(None, True, ["a", "b"]) == ["a", "b"]
    assert pick(None, False, ["a", "b"], "b") == ["b"] and pick(None, False, ["a"]) == ["a"]
    for wanted, serials, words in ((["x"], ["a"], "Không thấy thiết bị x"), (None, [], "Không có thiết bị"), (None, ["a", "b"], "nhiều thiết bị")):
        with pytest.raises(UserError, match=words):
            pick(wanted, False, serials)


def test_what_changed_in_the_design(ui):
    assert ui("changes", "--screen", "climate_default")[0] == 2 and "chưa có thông số" in ui.err
    ui("sync"), ui("gen"), ui("run", "--on-device", "--build")
    confirm(ui)
    assert ui("verify")[0] == 0
    code, out = ui("changes", "--screen", "climate_default")
    assert code == 0 and out.strip()
    code, data = ui("changes", "--screen", "climate_default", "--json")
    assert code == 0 and data["screen_id"] == "climate_default"


def test_a_project_without_a_repository(ui, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert ui("status")[0] == 2 and "screens.yaml" in ui.err
    assert ui("status", "--project", "nope")[0] == 2 and "nope" in ui.err
    from ui_match.store import create_project
    with Store(ui.data).session() as s:
        create_project(s, "alone")
        s.commit()
    assert ui("status", "--project", "alone")[0] == 2 and "chưa gắn" in ui.err
    assert ui("verify", "--project", "alone")[0] == 2 and "nghiệm thu cần kho mã" in ui.err


def test_an_unknown_screen_and_a_code_problem_are_named(ui):
    ui("sync")
    assert ui("run", "--screen", "nope")[0] == 2 and "nope" in ui.err
    ui("gen")
    source = next(ui.root.rglob("ClimateScreen.kt"))
    source.unlink()
    assert ui("status")[0] == 0


def test_no_token(ui, monkeypatch):
    monkeypatch.setattr(token, "get", lambda store: None)
    assert cli.main(["frames", LINK]) == 2


def test_saving_a_token(ui, monkeypatch):
    monkeypatch.setattr(cli.getpass, "getpass", lambda *_: " ")
    assert ui("token")[0] == 2
    monkeypatch.setattr(cli.getpass, "getpass", lambda *_: "figd_new")
    code, out = ui("token", LINK)
    assert code == 0 and "figd" not in out + ui.err and token.get(Store(ui.data)) == "figd_new"


# Setup by a person, and the server --------------------------------------------------------------------------------------

def test_a_person_is_asked_for_the_token(ui, monkeypatch):
    (ui.root / "settings.gradle").touch()
    monkeypatch.setattr(cli, "person_at_keyboard", lambda: True)
    monkeypatch.setattr(cli.getpass, "getpass", lambda *_: "")
    assert ui("setup", "--no-serve")[0] == 0 and token.get(Store(ui.data)) is None
    monkeypatch.setattr(cli.getpass, "getpass", lambda *_: "figd_typed")
    assert ui("setup", "--no-serve")[0] == 0 and token.get(Store(ui.data)) == "figd_typed" and "figd_typed" not in ui.err


def test_who_is_at_the_keyboard(monkeypatch):
    monkeypatch.setattr(sys, "stdin", None)
    assert not cli.person_at_keyboard()
    monkeypatch.setattr(sys, "stdin", io.StringIO())
    assert not cli.person_at_keyboard()
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(sys, "platform", "linux")
    assert cli.person_at_keyboard()


@pytest.fixture
def started(monkeypatch):
    """What the server would be started with."""
    seen = {}
    monkeypatch.setattr("uvicorn.run", lambda app, **options: seen.update(options, app=app))
    monkeypatch.setattr(cli.threading, "Timer", lambda after, open_, args: SimpleNamespace(start=lambda: seen.update(url=args[0])))
    return seen


def test_the_server_can_be_only_for_this_computer(ui, started):
    assert ui("serve", "--local", "--port", "8123")[0] == 0
    assert (started["host"], started["port"]) == ("127.0.0.1", 8123) and "url" not in started


def test_the_server_is_open_to_the_network_and_says_where(ui, started, monkeypatch):
    monkeypatch.setattr(cli, "own_addresses", lambda: ["10.0.0.7"])
    monkeypatch.setattr(sys, "platform", "win32")
    assert ui("serve", "--share")[0] == 0  # what older guides say
    assert started["host"] == "0.0.0.0"
    assert ui("serve")[0] == 0
    assert started["host"] == "0.0.0.0" and "http://10.0.0.7:8000" in ui.err and "Firewall" in ui.err


def test_setup_opens_the_web_app(ui, started):
    (ui.root / "settings.gradle").touch()
    assert ui("setup")[0] == 0
    assert started["url"].startswith("http://127.0.0.1:8000/?repo=")


def test_the_main_address_comes_first(monkeypatch):
    monkeypatch.setattr("aioice.ice.get_host_addresses", lambda **_: ["10.0.0.7", "169.254.1.1", "192.168.1.9"])

    class Socket:
        def __init__(self, *_): pass
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def connect(self, to): self.to = to
        def getsockname(self): return "192.168.1.9", 1
    monkeypatch.setattr(cli.socket, "socket", Socket)
    assert cli.own_addresses() == ["192.168.1.9", "10.0.0.7"]

    def offline(self, to):
        raise OSError
    monkeypatch.setattr(Socket, "connect", offline)
    assert cli.own_addresses() == ["10.0.0.7", "192.168.1.9"]


def test_python_dash_m(monkeypatch, capsys):
    import runpy
    monkeypatch.setattr(sys, "argv", ["ui-match", "--help"])
    with pytest.raises(SystemExit) as end:
        runpy.run_module("ui_match", run_name="__main__")
    assert end.value.code == 0 and "serve" in capsys.readouterr().out
