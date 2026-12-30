"""Creates the model that the configuration names."""
from __future__ import annotations

import importlib
import importlib.util
import inspect
from pathlib import Path

from .base import LLM

DEFAULT = "AgentRobot.llm.openai_compatible:OpenAICompatibleLLM"


def create_llm(settings: dict, base_dir: Path) -> LLM:
    """settings: the `llm` part of agent-robot.yaml.

    `class` is "file.py:ClassName" (next to the configuration file) or "package.module:ClassName".
    All other settings are passed to the class as arguments.
    """
    options = dict(settings)
    target = options.pop("class", None) or DEFAULT
    where, _, name = target.rpartition(":")
    if not where or not name:
        raise ValueError(f'llm.class must look like "company_llm.py:CompanyLLM", not "{target}"')
    cls = getattr(_load(where, base_dir), name, None)
    if cls is None:
        raise ValueError(f'"{where}" has no class "{name}"')
    try:
        inspect.signature(cls).bind(**options)
    except TypeError as e:
        raise ValueError(f"Wrong settings under llm for {name}: {e}") from None
    llm = cls(**options)
    if not callable(getattr(llm, "chat", None)):
        raise ValueError(f"{name} must be a subclass of LLM or PromptLLM")
    return llm


def _load(where: str, base_dir: Path):
    if not where.endswith(".py"):
        return importlib.import_module(where)
    path = (base_dir / where).resolve()
    if not path.is_file():
        raise ValueError(f"llm.class: {path} does not exist")
    spec = importlib.util.spec_from_file_location(f"agent_robot_custom_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
