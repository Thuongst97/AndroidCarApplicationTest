"""The tools that the model can call."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Callable

from .device import AdbDevice, Screen
from .device.adb import KEYS

# Commands that only read. `agent.adb_allow` in the configuration replaces this list.
READ_ONLY_ADB = ["getprop", "dumpsys", "pm list", "pm path", "cmd package list", "settings get", "settings list",
                 "logcat -d", "wm size", "wm density", "date", "ps", "am stack list", "cmd uimode night"]


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    run: Callable[..., str]
    changes_app: bool = True

    def schema(self) -> dict:
        return {"name": self.name, "description": self.description, "parameters": self.parameters}


def params(required: tuple = (), **properties) -> dict:
    return {"type": "object", "properties": properties, "required": list(required)}


def number(description: str) -> dict:
    return {"type": "number", "description": description}


def string(description: str, enum=None) -> dict:
    return {"type": "string", "description": description, **({"enum": list(enum)} if enum else {})}


ELEMENT = {"type": "integer", "description": "number of the element in the newest screen list"}
SLOW_SWIPE_MS = 500


class DeviceTools:
    """get_screen returns the screen that the model saw last."""

    def __init__(self, device: AdbDevice, tree, get_screen: Callable[[], Screen], adb_allow: list[str] | None = None):
        self.device = device
        self.tree = tree
        self.get_screen = get_screen
        self.adb_allow = READ_ONLY_ADB if adb_allow is None else adb_allow

    def look_only(self) -> list[Tool]:
        return [
            Tool("scroll", "Scroll to see more. direction is where to look: down shows what is further down.",
                 params(("direction",), direction=string("", ("down", "up", "left", "right")),
                        element=dict(ELEMENT, description="scrollable element, or leave out for the middle of the screen")),
                 self.scroll, False),
            Tool("wait", "Wait, then look at the screen again.", params(seconds=number("1 to 30")), self.wait, False),
        ]

    def all(self) -> list[Tool]:
        tools = [
            Tool("tap", "Tap an element.", params(("element",), element=ELEMENT), self.tap),
            Tool("tap_xy", "Tap a position. Only for something that is not in the element list.",
                 params(("x", "y"), x=number(""), y=number("")), self.tap_xy),
            Tool("long_press", "Press an element for one second.", params(("element",), element=ELEMENT), self.long_press),
            Tool("swipe", "Drag from one position to another, for example a slider.",
                 params(("x1", "y1", "x2", "y2"), x1=number(""), y1=number(""), x2=number(""), y2=number("")), self.swipe),
            Tool("type_text", "Type into a field. With element, that field is tapped first.",
                 params(("text",), text=string(""), element=ELEMENT), self.type_text),
            Tool("press_key", "Press a key of the device.", params(("key",), key=string("", KEYS)), self.press_key),
            Tool("list_apps", "List the package names of the installed apps.", params(), self.list_apps, False),
            Tool("open_app", "Start an app by package name. Only when the task does not say to open it from a screen.",
                 params(("package",), package=string("")), self.open_app),
        ]
        if self.adb_allow:
            allowed = "any command" if "*" in self.adb_allow else ", ".join(self.adb_allow)
            tools.append(Tool("adb_shell", f"Run one command in the shell of the device. Allowed: {allowed}.",
                              params(("command",), command=string("without `adb shell` in front")), self.adb_shell,
                              "*" in self.adb_allow))
        return self.look_only() + tools

    def _point(self, element) -> tuple[int, int, str]:
        found = self.get_screen().element(int(element))
        return *found.center, str(found)

    def tap(self, element) -> str:
        x, y, name = self._point(element)
        self.device.tap(x, y)
        return f"Tapped {name}."

    def tap_xy(self, x, y) -> str:
        self.device.tap(*self.get_screen().to_device(float(x), float(y)))
        return f"Tapped at {x:g},{y:g}."

    def long_press(self, element) -> str:
        x, y, name = self._point(element)
        self.device.long_press(x, y)
        return f"Pressed {name}."

    def swipe(self, x1, y1, x2, y2) -> str:
        screen = self.get_screen()
        start, end = screen.to_device(float(x1), float(y1)), screen.to_device(float(x2), float(y2))
        self.device.swipe(*start, *end, SLOW_SWIPE_MS)
        return "Swiped."

    def scroll(self, direction, element=None) -> str:
        screen = self.get_screen()
        x1, y1, x2, y2 = screen.element(int(element)).bounds if element else (0, 0, *screen.image.size)
        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        # Stay away from the edges, a swipe that starts there is a system gesture.
        dx, dy = round((x2 - x1) * 0.3), round((y2 - y1) * 0.3)
        moves = {"down": (cx, cy + dy, cx, cy - dy), "up": (cx, cy - dy, cx, cy + dy),
                 "right": (cx + dx, cy, cx - dx, cy), "left": (cx - dx, cy, cx + dx, cy)}
        if direction not in moves:
            raise ValueError("direction must be down, up, left or right")
        self.device.swipe(*moves[direction], SLOW_SWIPE_MS)
        return f"Scrolled {direction}."

    def wait(self, seconds=2) -> str:
        seconds = min(30.0, max(0.0, float(seconds)))
        time.sleep(seconds)
        return f"Waited {seconds:g} s."

    def type_text(self, text, element=None) -> str:
        if element:
            x, y, _ = self._point(element)
            self.device.tap(x, y)
            time.sleep(0.5)
        self.tree.type_text(str(text))
        return "Typed the text."

    def press_key(self, key) -> str:
        self.device.key(key)
        return f"Pressed {key}."

    def list_apps(self) -> str:
        return "\n".join(self.device.list_apps()) or "No apps found."

    def open_app(self, package) -> str:
        self.device.open_app(package)
        return f"Opened {package}."

    def adb_shell(self, command) -> str:
        command = str(command).strip().removeprefix("adb shell ").strip()
        if "*" not in self.adb_allow:
            if re.search(r"[;&|<>`$()\\\n\r]", command):
                raise ValueError("Only one plain command, without ; & | < > $ ( ) or `")
            if not any(command == a or command.startswith(a + " ") for a in self.adb_allow):
                raise ValueError(f"This command is not allowed. Allowed: {', '.join(self.adb_allow)}")
        out = self.device.shell(command, timeout=30).strip()
        return out if len(out) <= 4000 else out[:4000] + f"\n… {len(out) - 4000} more characters"


def check_args(tool: Tool, args: dict) -> dict:
    """Models invent and forget arguments. Say what is wrong in words that they can use."""
    known = tool.parameters["properties"]
    # Some models fill every optional argument with null or "".
    required = tool.parameters["required"]
    args = {k: v for k, v in args.items() if v is not None and (v != "" or k in required)}
    unknown = [k for k in args if k not in known]
    missing = [k for k in required if k not in args]
    if unknown or missing:
        problem = (f"missing {', '.join(missing)}. " if missing else "") + (f"unknown {', '.join(unknown)}. " if unknown else "")
        raise ValueError(f"{tool.name}: {problem}Arguments are: {', '.join(known) or 'none'}")
    for name, value in args.items():
        kind = known[name].get("type")
        if kind in ("integer", "number"):
            try:
                args[name] = float(value) if kind == "number" else int(float(value))
            except (TypeError, ValueError, OverflowError):
                raise ValueError(f"{tool.name}: {name} must be a number, not {value!r}") from None
        if "enum" in known[name] and value not in known[name]["enum"]:
            raise ValueError(f"{tool.name}: {name} must be one of {', '.join(known[name]['enum'])}")
    return args
