"""What the agent needs from a language model.

The agent only talks to `LLM.chat`. There are two ways to connect a model:

* `PromptLLM`: implement `ask(messages) -> str`. Enough for any model that answers with
  text. The tools are described in the prompt and the model answers with JSON.
* `LLM`: implement `chat(messages, tools) -> Reply`, for a model with its own tool calling.
"""
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


class LLMError(Exception):
    """The model could not be reached or refused the request. `status`: the HTTP code, if there was an answer."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


@dataclass
class ToolCall:
    name: str
    args: dict
    id: str = ""


@dataclass
class Message:
    """One message, in no vendor's format.

    role: "system", "user", "assistant" or "tool" (the result of a tool call).
    images: JPEG files as bytes.
    """
    role: str
    text: str = ""
    images: list[bytes] = field(default_factory=list)
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str = ""


@dataclass
class Reply:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    cut: bool = False  # the model reached its longest answer, so the last call may be broken


class LLM(ABC):
    #: False when the model cannot see pictures. The agent then sends the texts only.
    supports_images: bool = True

    @abstractmethod
    def chat(self, messages: list[Message], tools: list[dict]) -> Reply:
        """Send the conversation and return the next step.

        tools: [{"name": ..., "description": ..., "parameters": <JSON Schema>}, ...]
        Raise LLMError when there is no usable answer from the service.
        """

    def close(self) -> None:
        """The turn of the agent is over. For a model that keeps something open between two calls."""


class PromptLLM(LLM):
    """For models without tool calling: the answer is plain text that holds one JSON object."""

    @abstractmethod
    def ask(self, messages: list[Message]) -> str | Reply:
        """Send the messages (roles system, user and assistant only) and return the text."""

    def chat(self, messages: list[Message], tools: list[dict]) -> Reply:
        answer = self.ask(to_plain_messages(messages, tools))
        reply = answer if isinstance(answer, Reply) else Reply(text=answer or "")
        call, thought = parse_json_call(reply.text)
        if call:
            reply.text, reply.tool_calls = thought, [call]
        return reply


def describe_tools(tools: list[dict]) -> str:
    lines = ["# Answer format",
             "Answer with exactly ONE JSON object and nothing else:",
             '{"thought": "<one short sentence>", "tool": "<tool name>", "args": {<arguments>}}',
             "", "# Tools"]
    for tool in tools:
        props = tool["parameters"].get("properties", {})
        required = tool["parameters"].get("required", [])
        lines.append(f'- {tool["name"]}: {tool["description"]}')
        for name, schema in props.items():
            kind = "|".join(map(str, schema["enum"])) if "enum" in schema else schema.get("type", "string")
            need = "required" if name in required else "optional"
            lines.append(f'    {name} ({kind}, {need}): {schema.get("description", "")}'.rstrip(": "))
    return "\n".join(lines)


def to_plain_messages(messages: list[Message], tools: list[dict]) -> list[Message]:
    """Tool calls become JSON text and tool results become user messages.

    Neighbours with the same role are joined, because some services insist on user and
    assistant taking turns.
    """
    plain: list[Message] = []
    for m in messages:
        role, text = m.role, m.text
        if role == "system":
            text = f"{text}\n\n{describe_tools(tools)}"
        elif role == "tool":
            role, text = "user", f"Result: {text}"
        elif role == "assistant" and m.tool_calls:
            call = m.tool_calls[0]
            text = json.dumps({"thought": m.text, "tool": call.name, "args": call.args}, ensure_ascii=False)
        if plain and plain[-1].role == role:
            last = plain[-1]
            plain[-1] = Message(role, f"{last.text}\n\n{text}", last.images + m.images)
        else:
            plain.append(Message(role, text, list(m.images)))
    return plain


def parse_json_call(text: str) -> tuple[ToolCall | None, str]:
    """Find the tool call in an answer, also inside ``` fences or after some words."""
    decoder = json.JSONDecoder()
    # Reasoning models may put drafts of the answer in here.
    text = text.rsplit("</think>", 1)[-1]
    position = text.find("{")
    while position != -1:
        try:
            data, _ = decoder.raw_decode(text, position)
        except json.JSONDecodeError:
            position = text.find("{", position + 1)
            continue
        if isinstance(data, dict):
            name = data.get("tool") or data.get("name")
            args = data.get("args", data.get("arguments", data.get("parameters")))
            if isinstance(name, str):
                return ToolCall(name, args if isinstance(args, dict) else {}), str(data.get("thought", ""))
        position = text.find("{", position + 1)
    return None, text
