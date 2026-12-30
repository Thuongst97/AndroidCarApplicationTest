"""The keywords in a real Robot Framework run, with a pretended app and model."""
import io
from pathlib import Path

import pytest
from robot import run

from AgentRobot.cli import main
from AgentRobot.config import ConfigError, load_config

SETUP = """
from AgentRobot.agent import Agent, Settings
from fakes import FakeApp, Script
def use(library, broken, *answers):
    app = FakeApp(broken=broken)
    library._agent = Agent(Script(*map(eval, answers)), app, app, Settings(settle=0), library._log_step)
"""
SUITE = """*** Settings ***
Library    AgentRobot
Library    setup_fakes.py

*** Test Cases ***
Works
    ${lib} =    Get Library Instance    AgentRobot
    Use    ${lib}    ${False}    ("tap", {"element": 2})    ("tap", {"element": 2})    ("finish", {"status": "passed", "reason": "up <b>", "seen": ["21.5°"]})
    ...    ("finish", {"status": "passed", "reason": "", "value": "21.5", "seen": ["21.5°"]})    ("finish", {"status": "passed", "reason": "", "element": 2})
    ...    ("finish", {"status": "passed", "reason": "", "seen": ["22.0°"]})
    Agent Do    Open Climate
    ...         and raise the temperature
    ${value} =    Agent Get    the temperature
    Should Be True    ${value} == 21.5
    ${button} =    Agent Click    plus
    Should Be Equal    ${button.description}    Increase temperature
    Agent Verify    It is 22 degrees

Broken
    ${lib} =    Get Library Instance    AgentRobot
    Use    ${lib}    ${True}    ("tap", {"element": 2})    ("finish", {"status": "failed", "reason": "stays at 21"})
    Agent Do    Raise it

Not There
    ${lib} =    Get Library Instance    AgentRobot
    Use    ${lib}    ${True}    ("finish", {"status": "blocked", "reason": "no such button"})
    Agent Click    the seat button
"""


def test_keywords_and_log(tmp_path):
    (tmp_path / "setup_fakes.py").write_text(SETUP)
    (tmp_path / "s.robot").write_text(SUITE.replace("Library    setup", "Library    BuiltIn\nLibrary    setup"), encoding="utf-8")
    out = io.StringIO()
    failed = run(str(tmp_path / "s.robot"), outputdir=str(tmp_path / "out"), stdout=out, stderr=out,
                 pythonpath=str(Path(__file__).parent))
    assert failed == 2, out.getvalue()
    text = out.getvalue()
    assert "FAILED: stays at 21" in text and "BLOCKED: no such button" in text and "AgentError" not in text
    log = (tmp_path / "out" / "output.xml").read_text(encoding="utf-8")
    assert "up &amp;lt;b&amp;gt;" in log
    assert len(list((tmp_path / "out" / "agent-robot").glob("*.jpg"))) == 9


def test_config(tmp_path, monkeypatch):
    monkeypatch.delenv("NO_SUCH_KEY", raising=False)
    monkeypatch.delenv("AGENT_ROBOT_CONFIG", raising=False)
    file = tmp_path / "agent-robot.yaml"
    file.write_text("llm: {base_url: '${NO_SUCH_KEY:-http://x}', model: m}\nagent: {max_steps: 3}\n")
    (tmp_path / "sub").mkdir()
    monkeypatch.chdir(tmp_path / "sub")
    assert load_config().llm["base_url"] == "http://x"
    for text in ("llm: {key: '${NO_SUCH_KEY}'}", "llm: {model: m}\nagent: {max_step: 3}", "device: {}", "[1]", "llm: [", "llm: text"):
        file.write_text(text)
        with pytest.raises(ConfigError):
            load_config()


def test_init_keeps_existing_files(tmp_path, capsys):
    (tmp_path / "company_llm.py").write_text("mine")
    assert main(["init", str(tmp_path)]) == 0
    assert (tmp_path / "company_llm.py").read_text() == "mine"
    assert load_config(tmp_path / "agent-robot.yaml").agent["max_steps"] == 25
    assert run(str(tmp_path / "climate.robot"), dryrun=True, output=None, log=None, report=None, stdout=io.StringIO()) == 0
