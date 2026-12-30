"""The loop: look at the screen, ask the model, do the step, look again."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .device import AdbDevice, DeviceError, Element, Screen, parse_tree
from .llm import LLM, Message
from .tools import DeviceTools, Tool, check_args, number, params, string

PROMPT = (Path(__file__).parent / "prompts" / "system.md").read_text(encoding="utf-8")
SEEN = {"type": "array", "items": {"type": "string"}, "description": "exact texts from the element lists that prove it"}
IN_PICTURE = string("what the picture shows, only when no element text can prove it")
MAX_BAD_ANSWERS = 3

FINISH = {
    "do": """- Call `finish` when the whole task is done, or cannot be done.
- status "passed": every step is done and the screen shows the result that the task asks for.
- status "failed": the app behaves wrongly, for example the value does not change. A failed test is a useful result, so say it plainly.
- status "blocked": you could not test it, for example the app or the element is not there.""",
    "verify": """- Only look, do not change anything. Then call `finish`.
- status "passed": the screen shows that ALL of the statement is true.
- status "failed": any part of it is not true.
- status "blocked": the screen does not let you decide.""",
    "get": """- Only look, do not change anything. Then call `finish` with the value that was asked for.
- status "passed": you found it. `value` is only the value, without other words, written as on the screen.
- status "blocked": it is not there.""",
    "find": """- Only look, do not change anything. Scroll if it is not visible yet. Then call `finish` with the element that was asked for.
- status "passed": give its number in `element`. Prefer the element that reacts to a tap. If it is not in the list but is in the picture, give `x` and `y`.
- status "blocked": it is not there. Never give the closest other element instead.""",
}


class AgentError(Exception):
    """The agent could not come to a result."""
    ROBOT_SUPPRESS_NAME = True


@dataclass
class Result:
    status: str  # passed, failed or blocked
    reason: str = ""
    value: str = ""
    element: Element | None = None
    steps: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0


@dataclass
class Step:
    """One answer of the model, for the log. screen is what the model saw."""
    number: int
    screen: Screen
    thought: str
    action: str
    result: str = ""


@dataclass
class Settings:
    max_steps: int = 25
    timeout: float = 300
    settle: float = 1.0          # seconds between an action and the next look
    max_side: int = 1280         # longest side of the picture for the model
    coordinates: str = "image"   # or "1000"
    keep_screens: int = 2        # older screen lists are removed from the conversation
    adb_allow: list[str] | None = None
    instructions: str = ""       # knowledge about the app or the car, for every task

    def __post_init__(self):
        self.coordinates = str(self.coordinates)
        if self.coordinates not in ("image", "1000"):
            raise ValueError('agent.coordinates must be "image" or "1000"')
        if self.keep_screens < 1 or self.max_steps < 1:
            raise ValueError("agent.keep_screens and agent.max_steps must be at least 1")


@dataclass
class _Run:
    mode: str
    screen: Screen
    messages: list[Message]
    seen: list[Screen] = field(default_factory=list)
    screens: list[tuple[int, str]] = field(default_factory=list)  # index of the message, text without the screen
    acted: bool = False
    warned: bool = False


class Agent:
    def __init__(self, llm: LLM, device: AdbDevice, tree, settings: Settings | None = None,
                 on_step: Callable[[Step], None] = lambda step: None):
        self.llm = llm
        self.device = device
        self.tree = tree
        self.settings = settings or Settings()
        self.on_step = on_step

    def look(self) -> Screen:
        image = self.device.screenshot()
        elements, error = [], ""
        try:
            elements = parse_tree(self.tree.xml(), *image.size, display=self.device.display)
        except (DeviceError, ValueError) as e:
            error = str(e)
            if not self.llm.supports_images:
                raise DeviceError(f"{error}. The model cannot see pictures, so there is nothing to work with.") from e
        return Screen(image, elements, error, self.settings.max_side, self.settings.coordinates)

    def run(self, task: str, mode: str = "do", max_steps: int | None = None, timeout: float | None = None) -> Result:
        if not task.strip():
            raise ValueError("The prompt is empty")
        s = self.settings
        max_steps, timeout = max_steps or s.max_steps, timeout or s.timeout
        start = time.monotonic()
        result = Result("blocked")
        system = PROMPT.format(picture=" and a picture with the same numbers" if self.llm.supports_images else "",
                               finish=FINISH[mode])
        if s.instructions.strip():
            system += f"\nAbout this device and app\n{s.instructions.strip()}\n"
        run = _Run(mode, self.look(), [Message("system", system)])
        self._add_screen(run, f"Task: {task}")
        device_tools = DeviceTools(self.device, self.tree, lambda: run.screen, s.adb_allow)
        tools = {t.name: t for t in (device_tools.all() if mode == "do" else device_tools.look_only())}
        tools["finish"] = finish_tool(mode)
        schemas = [t.schema() for t in tools.values()]
        bad_answers = repeats = 0
        last_call = None

        while True:
            result.seconds = time.monotonic() - start
            if result.steps >= max_steps:
                result.reason = f"no result after {max_steps} steps"
                return result
            if result.seconds > timeout:
                result.reason = f"no result after {timeout:g} s"
                return result
            reply = self.llm.chat(run.messages, schemas)
            result.steps += 1
            result.input_tokens += reply.input_tokens
            result.output_tokens += reply.output_tokens
            call = reply.tool_calls[0] if reply.tool_calls else None
            if call:
                call.id = call.id or f"call_{result.steps}"
            action = f"{call.name}({', '.join(f'{k}={v!r}' for k, v in call.args.items())})" if call else "(no tool call)"
            step = Step(result.steps, run.screen, reply.text.strip(), action)
            # Only the first call counts: the numbers of a second one would belong to an old screen.
            run.messages.append(Message("assistant", reply.text, tool_calls=[call] if call else []))

            try:
                if not call:
                    raise ValueError("Answer with exactly one tool call.")
                if call.name not in tools:
                    raise ValueError(f'There is no tool "{call.name}". Tools: {", ".join(tools)}')
                tool = tools[call.name]
                args = check_args(tool, call.args)
                if call.name == "finish":
                    self._finish(run, result, **args)
                    step.result = f"{result.status}: {result.reason}"
                    self.on_step(step)
                    result.seconds = time.monotonic() - start
                    return result
                text = tool.run(**args)
            except (ValueError, DeviceError) as e:
                # The model gets the message and can correct itself.
                bad_answers += 1
                step.result = f"Error: {e}"
                self.on_step(step)
                if bad_answers >= MAX_BAD_ANSWERS:
                    raise AgentError(f"{MAX_BAD_ANSWERS} steps in a row did not work. The last one: {action}: {e}") from None
                run.messages.append(Message("tool" if call else "user", step.result, tool_call_id=call.id if call else ""))
                continue

            bad_answers = 0
            run.acted |= tool.changes_app
            if call.name != "wait":
                time.sleep(s.settle)
            before, run.screen = run.screen, self.look()
            changes = describe_changes(before, run.screen)
            repeats = repeats + 1 if (call.name, args) == last_call and not changes else 0
            last_call = (call.name, args)
            text = f"{text}\n{changes or 'The screen did not change.'}"
            if repeats >= 2:
                text += "\nYou did this several times without an effect. Try another way, or finish."
            step.result = text
            self.on_step(step)
            run.messages.append(Message("tool", text, tool_call_id=call.id))
            self._add_screen(run, "The screen now:")

    def _add_screen(self, run: _Run, intro: str) -> None:
        run.seen.append(run.screen)
        images = [run.screen.jpeg()] if self.llm.supports_images else []
        run.messages.append(Message("user", f"{intro}\n\n{run.screen.describe()}", images))
        run.screens.append((len(run.messages) - 1, intro))
        # Old screens cost many tokens and their element numbers mislead the model.
        for index, _ in run.screens[:-1]:
            run.messages[index].images = []
        for index, old_intro in run.screens[:-self.settings.keep_screens]:
            run.messages[index].text = f"{old_intro}\n(old screen, removed)"

    def _finish(self, run: _Run, result: Result, status, reason="", seen=None, seen_in_picture="",
                value="", element=None, x=None, y=None) -> None:
        """Checks the answer before it counts. ValueError sends it back to the model."""
        seen = [seen] if isinstance(seen, str) else [str(t) for t in seen or []]
        if status == "passed":
            if run.mode == "do" and not run.acted and not run.warned:
                run.warned = True
                raise ValueError("You have not done anything on the device yet. Do the task first. "
                                 "If it really asks only for a check, call finish again.")
            if run.mode == "get" and str(value) == "":
                raise ValueError("value is missing")
            if run.mode == "find":
                if element is not None:
                    result.element = run.screen.element(element)
                elif x is not None and y is not None:
                    px, py = run.screen.to_device(x, y)
                    result.element = Element(bounds=(px, py, px, py), label=str(reason))
                else:
                    raise ValueError("element is missing (or x and y)")
            else:
                invented = [t for t in seen if not any(screen.shows(t) for screen in run.seen)]
                if invented:
                    raise ValueError(f"These texts were not on any screen: {invented}. Copy texts exactly from the "
                                     "element list, or change your status.")
                if not seen and not (seen_in_picture and self.llm.supports_images):
                    raise ValueError("Give the proof: texts from the element list in `seen`"
                                     + (", or `seen_in_picture`." if self.llm.supports_images else "."))
        result.status, result.reason, result.value = status, str(reason), str(value)
        proof = [f'"{t}"' for t in seen] + ([str(seen_in_picture)] if seen_in_picture else [])
        if proof and run.mode != "find":
            result.reason += f" (seen: {', '.join(proof)})"


def finish_tool(mode: str) -> Tool:
    statuses = ("passed", "failed", "blocked") if mode in ("do", "verify") else ("passed", "blocked")
    properties = {"status": string("", statuses), "reason": string("one or two sentences for the test report")}
    if mode == "get":
        properties["value"] = string("the value that was asked for")
    if mode == "find":
        properties |= {"element": {"type": "integer", "description": "number of the element"}, "x": number(""), "y": number("")}
    else:
        properties |= {"seen": SEEN, "seen_in_picture": IN_PICTURE}
    return Tool("finish", "Give the result. This ends the task.", params(("status", "reason"), **properties), lambda: "")


def describe_changes(before: Screen, after: Screen) -> str:
    """Stays in the conversation when the old screens are gone, so values can be compared."""
    if before.signature() == after.signature():
        return ""
    old, new = ({f'"{e.label}"' + "".join(f" ({f})" for f in e.flags if f in ("checked", "not checked", "selected", "disabled"))
                 for e in s.elements if e.label} for s in (before, after))
    gone, came = sorted(old - new), sorted(new - old)
    parts = [f"{title}: {', '.join(items[:15])}{' …' if len(items) > 15 else ''}"
             for title, items in (("No longer on the screen", gone), ("New on the screen", came)) if items]
    return "\n".join(parts) or "The picture or positions changed, the texts did not."
