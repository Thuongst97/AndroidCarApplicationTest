"""Command line: set up a project, check it, and try prompts without Robot Framework."""
from __future__ import annotations

import argparse
import shutil
import sys
import time
from pathlib import Path

from .agent import AgentError, Step
from .config import ConfigError, load_config
from .device import DeviceError
from .llm import LLMError, Message
from .tools import params, string

STARTER = Path(__file__).parent / "starter"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agent-robot", description=__doc__)
    parser.add_argument("--config", default=None, help="agent-robot.yaml, otherwise searched from the current folder up")
    parser.add_argument("--serial", default="", help="device, as in `adb devices`")
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="create agent-robot.yaml, company_llm.py and an example test")
    init.add_argument("folder", nargs="?", default=".")
    commands.add_parser("doctor", help="check the device and the model")
    screen = commands.add_parser("screen", help="show what the agent sees")
    screen.add_argument("--save", metavar="FILE.jpg", help="also save the picture with the numbers")
    for name, text in (("do", "do a task"), ("verify", "check a statement"), ("get", "read a value"), ("find", "find an element")):
        commands.add_parser(name, help=text).add_argument("prompt", nargs="+")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # a Windows console may not know every letter
        stream.reconfigure(errors="replace")
    try:
        if args.command == "init":
            return start_project(Path(args.folder))
        config = load_config(args.config)
        if args.serial:
            config.device["serial"] = args.serial
        agent = config.create_agent()
        if args.command == "doctor":
            return doctor(agent)
        if args.command == "screen":
            look = agent.look()
            print(look.describe())
            if args.save:
                Path(args.save).write_bytes(look.jpeg())
            return 0
        agent.on_step = print_step
        result = agent.run(" ".join(args.prompt), args.command)
        print(f"\n{result.status.upper()}: {result.reason}")
        if result.value:
            print(f"Value: {result.value}")
        if result.element:
            print(f"Element: {result.element} at {result.element.center}")
        print(f"{result.steps} steps, {result.seconds:.0f} s, {result.input_tokens} + {result.output_tokens} tokens")
        return 0 if result.status == "passed" else 1
    except (AgentError, ConfigError, DeviceError, LLMError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2


def print_step(step: Step) -> None:
    print(f"{step.number}. {step.action}")
    for line in filter(None, [step.thought, *step.result.splitlines()]):
        print(f"   {line}")


def start_project(folder: Path) -> int:
    folder.mkdir(parents=True, exist_ok=True)
    for source in sorted(STARTER.iterdir()):
        if not source.is_file():
            continue
        target = folder / source.name
        if target.exists():
            print(f"kept    {target}")
        else:
            shutil.copyfile(source, target)
            print(f"created {target}")
    print("\nNext: put your model into agent-robot.yaml, then run `agent-robot doctor`.")
    return 0


def doctor(agent) -> int:
    print(f"Device  {agent.device.serial}, display {agent.device.display}")
    look = agent.look()
    print(f"Screen  {look.image.width} x {look.image.height}, {len(look.elements)} elements from {agent.tree.name}"
          + (f", but no device tree: {look.tree_error}" if look.tree_error else ""))
    print(f"Model   {type(agent.llm).__name__}, pictures: {'yes' if agent.llm.supports_images else 'no'}")
    # A picture that is known, so the answer shows whether the model really sees it.
    from io import BytesIO

    from PIL import Image
    out = BytesIO()
    Image.new("RGB", (320, 180), "red").save(out, "JPEG")
    sees = agent.llm.supports_images
    tool = {"name": "answer", "description": "Give the answer.",
            "parameters": params(("color",), color=string("one English word"))}
    question = "Which color is the picture? " if sees else "Which color is a ripe tomato? "
    start = time.monotonic()
    reply = agent.llm.chat([Message("system", "You answer with tools."),
                            Message("user", question + "Call the tool answer.", [out.getvalue()] if sees else [])], [tool])
    print(f"        answered in {time.monotonic() - start:.1f} s")
    call = reply.tool_calls[0] if reply.tool_calls else None
    if not call or call.name != "answer":
        print(f"PROBLEM The model did not call the tool. It said: {reply.text[:300]!r}\n"
              '        Set llm.tools to "prompt", or see docs/CUSTOM_LLM.md.')
        return 1
    if "red" not in str(call.args.get("color", "")).lower():
        print(f"PROBLEM The model answered {call.args}, but red is right."
              + (" If it cannot see pictures, set llm.images to false." if sees else ""))
        return 1
    print("Ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
