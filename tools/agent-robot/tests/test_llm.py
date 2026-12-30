import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from AgentRobot.llm import LLMError, Message, OpenAICompatibleLLM, PromptLLM, Reply, ToolCall, create_llm
from AgentRobot.llm.base import parse_json_call

TOOLS = [{"name": "tap", "description": "Tap.", "parameters": {"type": "object", "required": ["element"],
          "properties": {"element": {"type": "integer", "description": "number"}}}}]


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            size = int(self.headers["Content-Length"])
            http.requests.append((dict(self.headers), json.loads(self.rfile.read(size))))
            status, body = http.answers.pop(0)
            self.send_response(status)
            self.end_headers()
            self.wfile.write(body if isinstance(body, bytes) else json.dumps(body).encode())

        def log_message(self, *args):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    http.requests, http.answers = [], []
    http.url = f"http://127.0.0.1:{http.server_port}/v1"
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield http
    http.shutdown()


def answer(**message):
    return 200, {"choices": [{"message": message}], "usage": {"prompt_tokens": 7, "completion_tokens": 3}}


def test_native_tool_call(server):
    server.answers = [answer(content=None, tool_calls=[{"id": "a", "function": {"name": "tap", "arguments": '{"element": 3}'}}])]
    llm = OpenAICompatibleLLM(server.url, "m", "secret", extra_body={"temperature": 0})
    history = [Message("user", "hi", [b"jpg"]), Message("assistant", "", tool_calls=[ToolCall("tap", {"element": 1}, "x")]),
               Message("tool", "done", tool_call_id="x")]
    reply = llm.chat(history, TOOLS)
    assert reply == Reply("", [ToolCall("tap", {"element": 3}, "a")], 7, 3)
    headers, body = server.requests[0]
    assert headers["Authorization"] == "Bearer secret" and body["temperature"] == 0
    assert body["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert body["messages"][2] == {"role": "tool", "content": "done", "tool_call_id": "x"}


def test_prompt_tools(server):
    server.answers = [answer(content='```json\n{"thought": "t", "tool": "tap", "args": {"element": 2}}\n```')]
    llm = OpenAICompatibleLLM(server.url, "m", tools="prompt")
    reply = llm.chat([Message("system", "S"), Message("user", "a"), Message("user", "b")], TOOLS)
    assert reply.tool_calls == [ToolCall("tap", {"element": 2})] and reply.text == "t"
    body = server.requests[0][1]
    assert "tools" not in body and [m["role"] for m in body["messages"]] == ["system", "user"]
    assert "element (integer, required)" in body["messages"][0]["content"]


def test_retry_and_errors(server):
    llm = OpenAICompatibleLLM(server.url, "m", "secret", retries=1)
    server.answers = [(503, {}), answer(content="ok")]
    assert llm.chat([Message("user", "a")], []).text == "ok"
    for bad in ((401, b"no"), (200, b"<html>"), (200, {"error": "x"})):
        server.answers = [bad]
        with pytest.raises(LLMError) as e:
            llm.chat([Message("user", "a")], [])
        assert "secret" not in str(e.value)
    server.answers = [(429, {}), (429, {})]
    with pytest.raises(LLMError, match="429"):
        llm.chat([Message("user", "a")], [])


@pytest.mark.parametrize("text, expected", [
    ('I will {tap} it: {"tool": "tap", "args": {"element": 1}} ok', ToolCall("tap", {"element": 1})),
    ('<think>{"tool": "wait", "args": {}}</think>{"name": "tap", "arguments": {"element": 1}}', ToolCall("tap", {"element": 1})),
    ('{"tool": "wait"}', ToolCall("wait", {})),
    ("no json", None), ('{"a": 1}', None), ('{"tool": "tap", "args": {', None)])
def test_parse_json_call(text, expected):
    assert parse_json_call(text)[0] == expected


def test_own_class_from_a_file(tmp_path):
    (tmp_path / "mine.py").write_text(
        "from AgentRobot import PromptLLM\n"
        "class Mine(PromptLLM):\n"
        "    def __init__(self, url): self.url = url\n"
        "    def ask(self, messages): return '{\"tool\": \"tap\", \"args\": {\"element\": 5}}'\n")
    llm = create_llm({"class": "mine.py:Mine", "url": "u"}, tmp_path)
    assert isinstance(llm, PromptLLM)
    assert llm.chat([Message("user", "x")], TOOLS).tool_calls[0].args == {"element": 5}
    for settings in ({"class": "mine.py:Mine"}, {"class": "mine.py:Nope", "url": ""}, {"class": "gone.py:X"}, {"class": "Mine"}):
        with pytest.raises(ValueError):
            create_llm(settings, tmp_path)
