import importlib.util
import re
import zipfile
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("make_release", Path(__file__).parent.parent / "release" / "make_release.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def wheel(path, code):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("AgentRobot/__init__.py", code)
        z.writestr("agent_robot.dist-info/RECORD", str(path))
    return path


def test_changed_code_with_an_old_version_is_refused(tmp_path, monkeypatch, capsys):
    version = release.read_version()
    old = tmp_path / "out" / "agent-robot" / f"agent_robot-{version}-py3-none-any.whl"
    old.parent.mkdir(parents=True)
    wheel(old, "old")
    monkeypatch.setattr(release, "build_wheel", lambda temp: wheel(temp / old.name, "new"))
    args = ["--skip-tests", "--folder", str(tmp_path / "out"), "--zip-folder", str(tmp_path)]
    assert release.main(args) == 1
    assert "Raise __version__" in capsys.readouterr().err and old.is_file()


def test_same_code_built_twice_is_the_same(tmp_path):
    assert release.content(wheel(tmp_path / "a.whl", "x")) == release.content(wheel(tmp_path / "b.whl", "x"))


def test_kit_has_the_right_line_ends_and_working_links(tmp_path):
    release.fill_kit(tmp_path / "kit", wheel(tmp_path / "a.whl", "x"))
    kit = tmp_path / "kit"
    bat, sh = (kit / "setup.bat").read_bytes(), (kit / "setup.sh").read_bytes()
    assert bat.count(b"\n") == bat.count(b"\r\n") and b"\r" not in sh
    for page in ("README.md", "README.vi.md"):
        for link in re.findall(r"\]\((?!http)([^)#]+)\)", (kit / page).read_text(encoding="utf-8")):
            assert (kit / link).exists(), link


def test_wrong_arguments():
    for args in (["--platform", "win_amd64", "--python", "3.13"], ["--offline", "--platform", "win_amd64"]):
        with pytest.raises(SystemExit):
            release.main(args)
