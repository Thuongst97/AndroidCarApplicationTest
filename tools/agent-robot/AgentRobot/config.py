"""Reads agent-robot.yaml."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field, fields
from pathlib import Path

import yaml

from .agent import Agent, Settings
from .device import AdbDevice, create_tree_source
from .llm import create_llm

FILE_NAME = "agent-robot.yaml"
DEVICE_KEYS = {"serial", "display", "screenshot_display", "tree"}
VARIABLE = re.compile(r"\$\{(\w+)(?::-([^}]*))?\}")


class ConfigError(Exception):
    pass


@dataclass
class Config:
    base_dir: Path
    llm: dict
    device: dict = field(default_factory=dict)
    agent: dict = field(default_factory=dict)

    def create_agent(self) -> Agent:
        try:
            settings = Settings(**self.agent)
            llm = create_llm(self.llm, self.base_dir)
            options = dict(self.device)
            kind = options.pop("tree", "auto")
            device = AdbDevice(**options)
            return Agent(llm, device, create_tree_source(kind, device), settings)
        except ValueError as e:
            raise ConfigError(str(e)) from None


def find_config(path: str | os.PathLike | None = None) -> Path:
    if path or os.environ.get("AGENT_ROBOT_CONFIG"):
        file = Path(path or os.environ["AGENT_ROBOT_CONFIG"]).expanduser().resolve()
        if not file.is_file():
            raise ConfigError(f"{file} does not exist")
        return file
    here = Path.cwd().resolve()
    for folder in (here, *here.parents):
        if (folder / FILE_NAME).is_file():
            return folder / FILE_NAME
    raise ConfigError(f"No {FILE_NAME} in {here} or a folder above it. Create one with `agent-robot init`.")


def load_config(path: str | os.PathLike | None = None) -> Config:
    file = find_config(path)
    try:
        data = yaml.safe_load(file.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise ConfigError(f"{file}: {e}") from None
    if not isinstance(data, dict):
        raise ConfigError(f"{file} must have the parts llm, device and agent")
    _only(data, {"llm", "device", "agent"}, file.name)
    parts = {name: _expand(data.get(name) or {}, name) for name in ("llm", "device", "agent")}
    for name, part in parts.items():
        if not isinstance(part, dict):
            raise ConfigError(f"{file.name}: {name} must have settings below it")
    if not parts["llm"]:
        raise ConfigError(f"{file} has no llm settings")
    _only(parts["device"], DEVICE_KEYS, "device")
    _only(parts["agent"], {f.name for f in fields(Settings)}, "agent")
    return Config(file.parent, **parts)


def _only(data: dict, known: set, where: str) -> None:
    unknown = set(data) - known
    if unknown:
        raise ConfigError(f"Unknown setting in {where}: {', '.join(sorted(map(str, unknown)))}. Known: {', '.join(sorted(known))}")


def _expand(value, where: str):
    """${NAME} is an environment variable, ${NAME:-text} has a default."""
    if isinstance(value, dict):
        return {k: _expand(v, f"{where}.{k}") for k, v in value.items()}
    if isinstance(value, list):
        return [_expand(v, where) for v in value]
    if not isinstance(value, str):
        return value

    def replace(match):
        name, default = match.groups()
        found = os.environ.get(name) or default
        if found is None:
            raise ConfigError(f"{where} needs the environment variable {name}")
        return found

    return VARIABLE.sub(replace, value)
