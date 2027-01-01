"""GitHub Copilot through its official SDK (`microsoft-copilot-sdk`), which starts the Copilot runtime on this computer.

Copilot is an agent of its own. Here it is only the model: it gets the instructions and the tools of UI Match and none of its own,
so the rules of the harness hold. One session lives as long as the turn of our agent: the results of the tools go back into it,
which costs less than to send the whole conversation again."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import tempfile
import threading
from concurrent.futures import TimeoutError as Late
from functools import cache
from pathlib import Path

from .base import LLM, LLMError, Message, Reply, ToolCall

START = 600  # seconds: the first start downloads the runtime, about 100 MB
LOGIN = ("Chưa đăng nhập GitHub Copilot trên máy chạy UI Match. Chạy “copilot login” hoặc “gh auth login” trên máy đó, "
         "hoặc dán token GitHub có quyền Copilot Requests.")
FULL = 100_000  # tokens in one request: start again with the shortened conversation of UI Match

_lock = threading.Lock()
_loop: asyncio.AbstractEventLoop | None = None
_clients: dict[str, object] = {}
_starts = asyncio.Lock()
logging.getLogger("copilot").setLevel(logging.CRITICAL)  # it writes every refused request to the console, and we tell the person


def _run(work, seconds: float):
    """The SDK is asynchronous and the agent is not: everything of the SDK happens in one thread."""
    global _loop
    with _lock:
        if _loop is None:
            _loop = asyncio.new_event_loop()
            threading.Thread(target=_loop.run_forever, daemon=True, name="copilot").start()
    waiting = asyncio.run_coroutine_threadsafe(work, _loop)
    try:
        return waiting.result(seconds)
    except Late:
        waiting.cancel()
        raise LLMError(f"GitHub Copilot không trả lời trong {seconds:g} giây.") from None


@cache
def _empty_folder() -> str:
    return tempfile.mkdtemp(prefix="ui-match-copilot-")


def _new_client(token: str):
    from copilot import CopilotClient, RuntimeConnection
    runtime = RuntimeConnection.for_spawned_stdio(env={**os.environ, "COPILOT_TELEMETRY_DISABLED": "true"},
                                                  base_directory=os.environ.get("COPILOT_HOME") or str(Path.home() / ".copilot"))  # where `copilot login` keeps the account
    return CopilotClient(mode="empty", runtime=runtime, github={"token": token} if token else {"use_logged_in_user": True})


async def _client(token: str):
    async with _starts:
        if token not in _clients:
            client = _new_client(token)
            await client.start()
            if not (await client.get_auth_status()).is_authenticated:
                await client.stop()
                raise LLMError("GitHub không nhận token này. Cần token dạng github_pat_ của tài khoản cá nhân, có quyền Copilot Requests." if token else LOGIN, 401)
            _clients[token] = client
        return _clients[token]


async def _drop(token: str) -> None:
    async with _starts:
        if client := _clients.pop(token, None):
            try:
                await client.force_stop()
            except Exception:  # noqa: BLE001  it has ended already
                pass


class CopilotLLM(LLM):
    def __init__(self, model: str = "", api_key: str = "", images: bool = True, timeout: float = 300, options: dict | None = None):
        self.model, self.token, self.supports_images, self.timeout, self.options = model or "auto", api_key, images, timeout, options or {}
        self.session = None
        self._forget()

    def _forget(self) -> None:
        self.results: dict[str, asyncio.Future] = {}  # of every call; the result may come before the runtime asks for it
        self.waits: list[ToolCall] = []  # calls whose result the model waits for
        self.said: str | None = None  # its last answer, when it ended without a call
        self.last = 0  # tokens of the last request

    # ---- What the agent calls --------------------------------------------------------------------------------

    def chat(self, messages: list[Message], tools: list[dict]) -> Reply:
        for last in (False, True):
            try:
                _run(_client(self.token), START)
                return _run(self._chat(messages, tools), self.timeout)
            except LLMError:
                self.close()
                raise
            except Exception as e:  # noqa: BLE001  the SDK has many kinds
                self.close()
                if last or type(e).__name__ == "JsonRpcError":  # it answered, but with no
                    raise LLMError(f"GitHub Copilot: {e or type(e).__name__}") from e
                _run(_drop(self.token), 30)  # the runtime ended: a new one goes on
        raise AssertionError

    def close(self) -> None:
        if self.session:
            session, self.session = self.session, None
            asyncio.run_coroutine_threadsafe(self._end(session, list(self.results.values())), _loop)
        self._forget()

    # ---- In the thread of the SDK ------------------------------------------------------------------------------

    async def _end(self, session, waits: list) -> None:
        for w in waits:
            w.cancel()
        for step in (session.abort, session.disconnect, lambda: _clients[self.token].delete_session(session.session_id)):
            try:  # nothing of the design stays in the folder of Copilot
                await asyncio.wait_for(step(), 10)
            except Exception:  # noqa: BLE001
                pass

    async def _chat(self, messages: list[Message], tools: list[dict]) -> Reply:
        new = self._new(messages) if self.session and self.last < FULL else None
        if new is None:
            if self.session:
                await self._end(self.session, list(self.results.values()))
                self.session = None
                self._forget()
            await self._open(messages, tools)
            await self._send([m for m in messages if m.role != "system"], whole=True)
        elif self.waits:
            self._answer(new)
        else:
            self.said = None
            await self._send(new)
        return await self._next()

    def _new(self, messages: list[Message]) -> list[Message] | None:
        """What came after the last answer of this session. None: the conversation is another one now."""
        at = max((i for i, m in enumerate(messages) if m.role == "assistant"), default=-1)
        if at < 0:
            return None
        asked, new = messages[at], messages[at + 1:]
        if self.waits:
            same = [c.name for c in asked.tool_calls] == [c.name for c in self.waits]  # not the ids: our agent gives its own
            return new if same and [m.tool_call_id for m in new if m.role == "tool"] == [c.id for c in asked.tool_calls] else None
        return new if new and self.said is not None and not asked.tool_calls and asked.text.strip() == self.said.strip() and all(m.role == "user" for m in new) else None

    async def _open(self, messages: list[Message], tools: list[dict]) -> None:
        from copilot.session_events import AssistantMessageData, AssistantUsageData, SessionErrorData, SessionIdleData
        from copilot.tools import Tool
        kinds = (AssistantMessageData, AssistantUsageData, SessionErrorData, SessionIdleData)
        results, self.events = self.results, asyncio.Queue()

        async def call(asked):
            """The runtime waits here while UI Match does the call."""
            return await results.setdefault(asked.tool_call_id, asyncio.get_running_loop().create_future())

        made = [Tool(name=x["name"], description=x["description"], parameters=x["parameters"], handler=call, skip_permission=True, defer="never") for x in tools]
        events = self.events
        session = await (await _client(self.token)).create_session(
            **{"model": self.model, "system_message": {"mode": "replace", "content": "\n\n".join(m.text for m in messages if m.role == "system")},
               "tools": {"definitions": made, "available_tools": ["custom:*"]},  # nothing of Copilot itself: no shell, no files, no network
               "state": {"infinite_sessions": {"enabled": False}}, "working_directory": _empty_folder(), **self.options})
        session.on(lambda e: events.put_nowait(e.data) if isinstance(e.data, kinds) and not e.agent_id else None)
        self.session = session

    async def _send(self, messages: list[Message], whole: bool = False) -> None:
        images = [i for m in messages for i in m.images]
        await self.session.send(transcript(messages) if whole and len(messages) > 1 else "\n\n".join(m.text for m in messages), **(
            {"attachments": [{"type": "blob", "data": base64.b64encode(i).decode(), "mimeType": "image/jpeg"} for i in images]} if images else {}))

    def _answer(self, messages: list[Message]) -> None:
        """Gives the results back. Words and pictures that belong to them go with the last one."""
        from copilot.tools import ToolBinaryResult, ToolResult
        results = [m for m in messages if m.role == "tool"]
        rest = [m for m in messages if m.role != "tool"]
        for call, m in zip(self.waits, results):
            last = m is results[-1]
            text = "\n\n".join([m.text, *(x.text for x in rest if x.text)]) if last else m.text
            images = [i for x in (m, *(rest if last else ())) for i in x.images]
            self.results[call.id].set_result(ToolResult(text_result_for_llm=text, skip_large_output_processing=True,
                                         binary_results_for_llm=[ToolBinaryResult(base64.b64encode(i).decode(), "image/jpeg", "image", "picture") for i in images] or None))
        self.waits = []

    async def _next(self) -> Reply:
        """Until the model calls tools, or has nothing more to do."""
        reply = Reply()
        while True:
            try:
                x = await asyncio.wait_for(self.events.get(), 15)
            except TimeoutError:
                await _clients[self.token].ping()  # a runtime that ended says nothing any more
                continue
            kind = type(x).__name__
            if kind == "AssistantUsageData":
                self.last = (x.input_tokens or 0)
                reply.input_tokens += x.input_tokens or 0
                reply.output_tokens += x.output_tokens or 0
            elif kind == "SessionErrorData":
                raise LLMError(f"GitHub Copilot: {x.message}", x.status_code)
            elif kind == "SessionIdleData":
                self.said = reply.text
                return reply
            else:
                reply.text = "\n\n".join(p for p in (reply.text, (x.content or "").strip()) if p)
                if x.tool_requests:
                    for c in x.tool_requests:
                        self.results.setdefault(c.tool_call_id, asyncio.get_running_loop().create_future())
                        args = json.loads(c.arguments or "{}") if isinstance(c.arguments, str) else c.arguments
                        self.waits.append(ToolCall(c.name, args if isinstance(args, dict) else {}, c.tool_call_id))
                    reply.tool_calls = [ToolCall(c.name, dict(c.args), c.id) for c in self.waits]
                    return reply


def transcript(messages: list[Message]) -> str:
    """A session starts with one message, so an older conversation is told in it."""
    lines = ["The conversation so far. Go on from its end: call the next tool, or answer the person."]
    for m in messages:
        if m.role == "tool":
            lines.append(f"<result>\n{m.text}\n</result>")
        elif m.role == "assistant":
            lines.append("<you>\n" + "\n".join([*([m.text] if m.text else []), *(f"called {c.name} {json.dumps(c.args, ensure_ascii=False)}" for c in m.tool_calls)]) + "\n</you>")
        else:
            lines.append(f"<person>\n{m.text}\n</person>")
    return "\n\n".join(lines)


def models(token: str = "") -> list[str]:
    """The names that this account may use."""
    async def names():
        return [m.id for m in await (await _client(token)).list_models()]
    return _run(names(), START)
