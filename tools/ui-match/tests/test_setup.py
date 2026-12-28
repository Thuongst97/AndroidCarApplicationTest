import json
from pathlib import Path

import pytest
from helpers import FakeFigma, make_repo

from ui_match import cli
from ui_match.services import setup, token
from ui_match.store import Store

LINK = "https://www.figma.com/design/FILE/Climate?node-id=1-1"


@pytest.fixture
def ui(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("UI_MATCH_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("JAVA_HOME", "/jdk")

    def call(*argv):
        code = cli.main(list(argv), figma_client=FakeFigma().client, serials=lambda: call.serials)
        out = capsys.readouterr()
        call.err = out.err
        return code, out.out
    call.serials = ["fake"]
    return call


def test_doctor_says_what_is_missing(ui, tmp_path, monkeypatch):
    monkeypatch.setattr(token, "get", lambda store: None)
    ui.serials = []
    code, out = ui("doctor", "--json")
    assert code == 2 and {c["check"]: c["ok"] for c in json.loads(out)["checks"]} == {"device": False, "figma_token": False, "java": True, "repo": False}
    assert not (tmp_path / "data").exists(), "a check leaves nothing behind"
    monkeypatch.setattr(token, "get", lambda store: "figd_secret")
    root = make_repo(tmp_path / "repo")
    for name in ("gradlew", "gradlew.bat"):
        (root / name).touch()
    monkeypatch.chdir(root)
    ui.serials = ["A1"]
    code, out = ui("doctor", "--json")
    assert code == 0 and json.loads(out)["ok"] and "figd_secret" not in out


def test_frames_of_a_link(ui):
    code, out = ui("frames", LINK, "--json")
    data = json.loads(out)
    assert code == 0 and (data["figma_file"], data["linked_node"], data["frames"][0]["node_id"]) == ("FILE", "1:1", "1:1")
    assert ui("frames", "https://example.com/x")[0] == 2


def test_token_is_tried_then_saved_and_never_shown(ui, tmp_path, monkeypatch):
    monkeypatch.setattr(cli.getpass, "getpass", lambda _: " figd_secret ")
    code, out = ui("token", LINK)
    assert code == 0 and "figd" not in out + ui.err
    assert token.get(Store(tmp_path / "data")) == "figd_secret"
    code, out = ui("doctor", "--json")
    assert {c["check"]: c["ok"] for c in json.loads(out)["checks"]}["figma_token"] and "figd" not in out


def test_token_of_an_older_version_moves_to_the_database(store, no_real_token):
    assert token.get(store) is None
    no_real_token["figma"] = "figd_old"
    assert token.get(None) == "figd_old" and token.get(store) == "figd_old"
    no_real_token.clear()
    assert token.get(store) == "figd_old"
    token.save(store, "figd_new")
    assert token.get(Store(store.dir)) == "figd_new"


def test_install_skill(ui, tmp_path):
    assert ui("install-skill")[0] == 0
    skill = tmp_path / ".github/skills/figma-to-compose/SKILL.md"
    assert skill.read_text(encoding="utf-8").startswith("---\nname: figma-to-compose\n")
    (tmp_path / "AGENTS.md").write_text("# Ours\n", encoding="utf-8")
    for _ in range(2):  # again after an update
        assert ui("install-skill", "--agent", "claude", "--dir", "company/skills", "--agents-md")[0] == 0
    assert (tmp_path / ".claude/skills/figma-to-compose/references/screens-yaml.md").is_file()
    assert (tmp_path / "company/skills/figma-to-compose/SKILL.md").is_file()
    text = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert text.startswith("# Ours\n") and text.count(setup.MARK) == 1 and ".claude/skills/figma-to-compose/SKILL.md" in text


def test_setup_of_an_app_repository(ui, tmp_path, monkeypatch):
    monkeypatch.setattr(token, "get", lambda store: None)
    folder = tmp_path / "app" / "ui-match"
    folder.mkdir(parents=True)
    assert ui("setup", "--repo", str(folder), "--no-serve")[0] == 2 and "settings.gradle" in ui.err
    (folder.parent / "settings.gradle.kts").touch()
    (folder.parent / ".cursor").mkdir()
    for _ in range(2):  # the setup is also how one updates
        assert ui("setup", "--repo", str(folder), "--no-serve")[0] == 0
    skills = sorted(p.relative_to(folder.parent).as_posix() for p in folder.parent.rglob("SKILL.md"))
    assert skills == [f"{agent}/skills/{name}/SKILL.md" for agent in (".cursor", ".github") for name in ("figma-export-assets", "figma-sync-design", "figma-test-cases", "figma-to-compose")]


def test_setup_opens_the_first_page_that_helps(ui, tmp_path, monkeypatch):
    pages = []
    monkeypatch.setattr(token, "get", lambda store: "figd_secret")
    monkeypatch.setattr(cli, "serve", lambda a, page=None: pages.append(page) or 0)
    new = tmp_path / "new"
    new.mkdir()
    (new / "settings.gradle").touch()
    assert ui("setup", "--repo", str(new))[0] == 0 and pages[0].startswith("/projects/new?repo=")
    old = make_repo(tmp_path / "old")
    (old / "settings.gradle").touch()
    assert ui("setup", "--repo", str(old))[0] == 0, ui.err
    assert pages[1] == "/projects/1/pipeline"


def test_an_update_replaces_the_old_name_and_keeps_the_skills_of_the_team(ui, tmp_path):
    old, team = tmp_path / ".github/skills/ui-match", tmp_path / ".claude/skills/figma-to-compose/SKILL.md"
    (old / "references").mkdir(parents=True)
    (old / "SKILL.md").write_text("---\nname: ui-match\n---\n\n# UI Match full workflow\n", encoding="utf-8")
    team.parent.mkdir(parents=True)
    team.write_text("---\nname: figma-to-compose\n---\n\n# Our own way\n", encoding="utf-8")
    assert ui("install-skill", "--agent", "copilot", "--agent", "claude")[0] == 0
    assert not old.exists() and (tmp_path / ".github/skills/figma-to-compose/SKILL.md").is_file()
    assert "Our own way" in team.read_text(encoding="utf-8")
    assert "Giữ nguyên skill figma-to-compose" in ui.err or "Kept the skill" in ui.err


@pytest.mark.parametrize("skill", sorted(p.name for p in setup.SKILLS.iterdir()))
def test_the_skill_has_the_format_of_github_copilot(skill):
    """Copilot leaves out a skill with a wrong header without saying so."""
    import yaml
    head = yaml.safe_load((setup.SKILLS / skill / "SKILL.md").read_text(encoding="utf-8").split("---\n")[1])
    assert set(head) == {"name", "description", "argument-hint"} and all(isinstance(v, str) for v in head.values())
    assert setup.is_ours(setup.SKILLS / skill) and head["name"] == skill and len(head["description"]) <= 1024


def test_the_skill_only_names_commands_and_files_that_exist():
    import re
    commands = set(cli.parser()._subparsers._group_actions[0].choices)
    for path in setup.SKILLS.rglob("*.md"):
        text = path.read_text(encoding="utf-8")
        assert set(re.findall(r"`ui-match ([a-z][a-z-]*)", text)) <= commands
        assert all((path.parent / link).is_file() for link in re.findall(r"\]\((?!http)([^)]+)\)", text))
