"""The Robot Framework keywords."""
from __future__ import annotations

import html
import os
import time
import uuid
from pathlib import Path

from robot.api import logger
from robot.api.deco import keyword, library
from robot.libraries.BuiltIn import BuiltIn, RobotNotRunningError
from robot.utils import DotDict

from .agent import Agent, AgentError, Result, Step
from .config import load_config


@library(scope="SUITE")
class AgentRobot:
    """Tests an Android app from prompts. An AI agent looks at the screen, finds what the prompt
    means, taps it and checks the result. There are no xpaths or ids in a test.

    = Import =
    | Library    AgentRobot
    | Library    AgentRobot    config=${CURDIR}/agent-robot.yaml    serial=emulator-5554

    Without ``config``, ``agent-robot.yaml`` is searched in the current folder and the folders above it.
    ``serial`` replaces the device of the configuration.

    = Result =
    A keyword fails with ``FAILED:`` when the app does not behave as the prompt says, and with
    ``BLOCKED:`` when the agent could not test it, for example because the button was not found.
    Every step is in log.html with a screenshot and the reason.

    = With Appium =
    The keywords can be mixed with AppiumLibrary in one test. While an Appium session is open, the
    device tree is read from that session, because Android allows only one reader at a time.
    """

    def __init__(self, config: str = "", serial: str = ""):
        self._config = config
        self._serial = serial
        self._agent: Agent | None = None
        self._run_id = ""

    @property
    def agent(self) -> Agent:
        if self._agent is None:  # late, so that a dry run needs no device
            config = load_config(self._config or None)
            if self._serial:
                config.device["serial"] = self._serial
            self._agent = config.create_agent()
            self._agent.on_step = self._log_step
        return self._agent

    @keyword("Agent Do")
    def agent_do(self, *prompt: str, max_steps: int | None = None, timeout: float | None = None) -> str:
        """Does what the prompt says and checks the result that the prompt asks for.

        Several arguments are joined, so a long prompt can go over several lines.
        ``max_steps`` and ``timeout`` (seconds) replace the values of the configuration.

        | Agent Do    On the home screen, find the Climate app and open it.
        | ...         Tap the button that raises the driver temperature.
        | ...         The temperature must go up by 0.5 degrees.
        """
        return self._run("do", prompt, max_steps, timeout).reason

    @keyword("Agent Verify")
    def agent_verify(self, *statement: str, max_steps: int | None = None, timeout: float | None = None) -> str:
        """Fails unless the statement is true on the current screen. The agent may scroll, but not tap.

        | Agent Verify    The driver temperature is 21.5 degrees and the AC is on
        """
        return self._run("verify", statement, max_steps, timeout).reason

    @keyword("Agent Get")
    def agent_get(self, *question: str, max_steps: int | None = None, timeout: float | None = None) -> str:
        """Returns a value from the screen as text, for a comparison with normal keywords.

        | ${before} =    Agent Get    the driver temperature, only the number
        | Agent Click    the button that raises the driver temperature
        | ${after} =    Agent Get    the driver temperature, only the number
        | Should Be True    ${after} == ${before} + 0.5
        """
        return self._run("get", question, max_steps, timeout).value

    @keyword("Agent Find")
    def agent_find(self, *element: str, max_steps: int | None = None, timeout: float | None = None) -> dict:
        """Finds one element, scrolls to it if needed, and returns where it is. Does not tap it.

        The result has ``x``, ``y`` (center), ``bounds``, ``text``, ``description``, ``label``, ``id``,
        ``class``, ``package`` and ``states``.

        | ${button} =    Agent Find    the plus button of the driver temperature
        | Log    ${button.x}, ${button.y}
        """
        return DotDict(self._run("find", element, max_steps, timeout).element.as_dict())

    @keyword("Agent Click")
    def agent_click(self, *element: str, max_steps: int | None = None, timeout: float | None = None) -> dict:
        """Finds one element like `Agent Find` and taps its center. Replaces a click on an unstable xpath.

        | Agent Click    the Climate app icon
        """
        found = self.agent_find(*element, max_steps=max_steps, timeout=timeout)
        self.agent.device.tap(found["x"], found["y"])
        time.sleep(self.agent.settings.settle)
        logger.info(f"Tapped {found['label'] or found['id'] or 'the element'} at {found['x']},{found['y']}")
        return found

    @keyword("Open App")
    def open_app(self, package: str, restart: bool = True) -> None:
        """Starts an app by package name, without AI. ``restart`` stops it first, for a known start."""
        if restart:
            self.agent.device.stop_app(package.split("/")[0])
        self.agent.device.open_app(package)

    @keyword("Press Device Key")
    def press_device_key(self, key: str) -> None:
        """Presses a key without AI: home, back, enter, recents, volume_up, volume_down, …"""
        self.agent.device.key(key.lower())

    def _run(self, mode: str, words: tuple, max_steps, timeout) -> Result:
        self._run_id = uuid.uuid4().hex[:8]
        result = self.agent.run(" ".join(words), mode, max_steps, timeout)
        logger.info(f"{result.status}: {result.steps} steps, {result.seconds:.0f} s, "
                    f"{result.input_tokens} + {result.output_tokens} tokens")
        if result.status == "failed":
            raise AssertionError(f"FAILED: {result.reason}")
        if result.status != "passed":
            raise AgentError(f"BLOCKED: {result.reason}")
        return result

    def _log_step(self, step: Step) -> None:
        text = (f"<b>{step.number}. {html.escape(step.action)}</b>"
                + (f"<br><i>{html.escape(step.thought)}</i>" if step.thought else "")
                + f"<br>{html.escape(step.result).replace(chr(10), '<br>')}")
        folder = _output_dir()
        if folder:
            name = f"agent-robot/{self._run_id}-{step.number:02}.jpg"
            file = folder / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(step.screen.jpeg())
            text += f'<br><a href="{name}"><img src="{name}" style="max-width:800px;width:100%"></a>'
        logger.info(text, html=True)
        logger.debug(step.screen.describe())


def _output_dir() -> Path | None:
    try:
        return Path(BuiltIn().get_variable_value("${OUTPUT DIR}", os.curdir))
    except RobotNotRunningError:
        return None
