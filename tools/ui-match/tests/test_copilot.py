"""GitHub Copilot as the model. The SDK is a stand-in here: it plays the sessions that the real one has."""
import asyncio
import sys
import types
from types import SimpleNamespace as N

import pytest

from ui_match.store import UserError
from ui_match.llm import CopilotLLM, LLMError, Message, ToolCall, copilot
from ui_match.llm import settings


class AssistantMessageData(N): ...
class AssistantUsageData(N): ...
class SessionErrorData(N): ...
class SessionIdleData(N): ...


class JsonRpcError(Exception): ...


TOOLS = [{"name": n, "description": "d", "parameters": {"type": "object", "properties": {}}} for n in ("look", "read")]
START = [Message("system", "RULES"), Message("user", "hello", [b"jpg"])]


class Session:
    session_id = "s1"

    def __init__(self, hub, options):
        self.hub, self.options = hub, options

    def on(self, listen):
        self.emit = lambda data: listen(N(data=data, agent_id=None))

    async def send(self, text, attachments=()):
        self.hub.sent.append((text, list(attachments)))
        self.task = asyncio.create_task(self.play())

    async def play(self):
        while True:
            step = self.hub.steps.pop(0)
            self.emit(AssistantUsageData(input_tokens=10, output_tokens=2))
            if isinstance(step, SessionErrorData):
                return self.emit(step)
            text, calls = step if isinstance(step, tuple) else (step, [])
            self.emit(AssistantMessageData(content=text, tool_requests=[N(tool_call_id=i, name=n, arguments=a) for i, n, a in calls]))
            if not calls:
                return self.emit(SessionIdleData())
            handler = self.options["tools"]["definitions"][0].handler
            self.hub.results.append(await asyncio.gather(*(handler(N(tool_call_id=i)) for i, _, _ in calls)))

    async def abort(self): ...
    async def disconnect(self): ...


class Hub:
    def __init__(self):
        self.steps, self.sent, self.results, self.opened, self.deleted, self.clients = [], [], [], [], [], []
        self.signed_in, self.broken = True, []

    def client(self, token):
        hub = self

        class Client:
            async def start(self): hub.clients.append(token)
            async def stop(self): ...
            async def force_stop(self): ...
            async def get_auth_status(self): return N(is_authenticated=hub.signed_in)
            async def list_models(self): return [N(id="big"), N(id="small")]
            async def delete_session(self, name): hub.deleted.append(name)

            async def create_session(self, **options):
                if hub.broken:
                    raise hub.broken.pop(0)
                hub.opened.append(options)
                return Session(hub, options)
        return Client()


@pytest.fixture
def hub(monkeypatch):
    sdk, events, tools = types.ModuleType("copilot"), types.ModuleType("copilot.session_events"), types.ModuleType("copilot.tools")
    for kind in (AssistantMessageData, AssistantUsageData, SessionErrorData, SessionIdleData):
        setattr(events, kind.__name__, kind)
    tools.Tool, tools.ToolResult = N, N
    tools.ToolBinaryResult = lambda data, mime, kind, text: N(data=data, mime_type=mime)
    for name, module in (("copilot", sdk), ("copilot.session_events", events), ("copilot.tools", tools)):
        monkeypatch.setitem(sys.modules, name, module)
    found = Hub()
    monkeypatch.setattr(copilot, "_new_client", found.client)
    monkeypatch.setattr(copilot, "_clients", {})
    return found


def ended(hub, many=1):
    async def wait():
        while len(hub.deleted) < many:
            await asyncio.sleep(0.01)
    copilot._run(wait(), 5)


def test_one_session_for_a_turn(hub):
    hub.steps = [("I look.", [("1", "look", {"id": "a"}), ("2", "read", '{"id": "b"}')]), "Done", "Again"]
    llm = CopilotLLM(timeout=5)
    first = llm.chat(START, TOOLS)
    assert [(c.name, c.args, c.id) for c in first.tool_calls] == [("look", {"id": "a"}, "1"), ("read", {"id": "b"}, "2")]
    assert (first.text, first.input_tokens, first.output_tokens) == ("I look.", 10, 2)
    opened = hub.opened[0]
    assert opened["model"] == "auto" and opened["system_message"] == {"mode": "replace", "content": "RULES"}
    assert opened["tools"]["available_tools"] == ["custom:*"] and [t.name for t in opened["tools"]["definitions"]] == ["look", "read"]
    assert hub.sent[0][0] == "hello" and hub.sent[0][1][0]["mimeType"] == "image/jpeg"

    talk = [*START, Message("assistant", "I look.", tool_calls=[ToolCall(c.name, c.args, f"own-{c.id}") for c in first.tool_calls]),
            Message("tool", "one", tool_call_id="own-1"), Message("tool", "two", tool_call_id="own-2"), Message("user", "the picture", [b"png"])]
    assert llm.chat(talk, TOOLS).text == "Done"
    one, two = hub.results[0]
    assert one.text_result_for_llm == "one" and one.binary_results_for_llm is None
    assert two.text_result_for_llm == "two\n\nthe picture" and len(two.binary_results_for_llm) == 1

    assert llm.chat([*talk, Message("assistant", "Done"), Message("user", "more")], TOOLS).text == "Again"
    assert hub.sent[-1] == ("more", []) and len(hub.opened) == 1
    llm.close()
    ended(hub)


@pytest.mark.parametrize("change", ["other words", "no result", "too long"])
def test_another_conversation_starts_again(hub, change):
    hub.steps = [("", [("1", "look", {})]), "Done"] if change == "no result" else ["Hi", "Done"]
    llm = CopilotLLM(timeout=5)
    first = llm.chat(START, TOOLS)
    llm.last = copilot.FULL if change == "too long" else 0
    said = Message("assistant", "Other" if change == "other words" else first.text, tool_calls=first.tool_calls)
    assert llm.chat([*START, said, Message("user", "go on")], TOOLS).text == "Done"
    assert len(hub.opened) == 2 and hub.deleted == ["s1"]
    assert "<person>\nhello\n</person>" in hub.sent[1][0] and "RULES" not in hub.sent[1][0] and len(hub.sent[1][1]) == 1


def test_transcript_tells_calls_and_results():
    text = copilot.transcript([Message("user", "a"), Message("assistant", "b", tool_calls=[ToolCall("look", {"id": "ô"}, "1")]), Message("tool", "c", tool_call_id="1")])
    assert '<you>\nb\ncalled look {"id": "ô"}\n</you>' in text and "<result>\nc\n</result>" in text


def test_the_agent_stays_in_one_session(hub, store):
    from test_chat import Web
    llm = CopilotLLM(timeout=5)
    web = Web(store, model=llm)
    hub.steps = [("", [("1", "guide", {"topic": "workflow"})]), ("", [("2", "guide", {"topic": "screens-yaml"})]), "Ready."]
    chat = web.say("hi")
    assert web.items(chat)[-1].text == "Ready." and len(hub.opened) == 1 and len(hub.results) == 2
    ended(hub)  # the agent closes it at the end of its turn


def test_problems(hub, monkeypatch):
    hub.signed_in = False
    with pytest.raises(LLMError, match="copilot login"):
        CopilotLLM().chat(START, TOOLS)
    with pytest.raises(LLMError, match="github_pat_") as e:
        CopilotLLM(api_key="t").chat(START, TOOLS)
    assert e.value.status == 401 and not copilot._clients
    hub.signed_in = True
    hub.steps = [SessionErrorData(message="quota", status_code=402)]
    with pytest.raises(LLMError, match="quota") as e:
        CopilotLLM(timeout=5).chat(START, TOOLS)
    assert e.value.status == 402
    hub.broken, hub.steps = [RuntimeError("gone")], ["Back"]
    before = len(hub.clients)
    assert CopilotLLM(timeout=5).chat(START, TOOLS).text == "Back" and len(hub.clients) == before + 1  # a new runtime
    hub.broken = [RuntimeError("gone"), RuntimeError("gone again")]
    with pytest.raises(LLMError, match="gone again"):
        CopilotLLM(timeout=5).chat(START, TOOLS)
    monkeypatch.setattr(Session, "play", lambda self: asyncio.sleep(9))
    with pytest.raises(LLMError, match="không trả lời trong 0.1 giây"):
        CopilotLLM(timeout=0.1).chat(START, TOOLS)


def test_connect(hub, store):
    with pytest.raises(UserError, match="ghp_"):
        settings.connect_copilot(store, "", "ghp_old")
    hub.steps = [("", [("1", "ready", {"color": "red"})])]
    settings.connect_copilot(store, "", " github_pat_x ")
    assert settings.saved(store) == {"provider": "copilot", "model": "auto", "api_key": "github_pat_x"}
    shown = settings.shown(store)
    assert shown["copilot"] and shown["ready"] and shown["name"] == "GitHub Copilot, auto" and "github_pat_x" not in str(shown)
    llm = settings.create(store)
    assert isinstance(llm, CopilotLLM) and llm.token == "github_pat_x"
    hub.steps = ["I see nothing", ("", [("1", "ready", {"color": "red"})])]  # it cannot see: the next try has no picture
    settings.connect_copilot(store, "small")
    assert settings.saved(store) == {"provider": "copilot", "model": "small", "api_key": "github_pat_x", "images": False}
    hub.broken = [JsonRpcError("Model x is not available")] * 2
    with pytest.raises(UserError, match="Mô hình dùng được: big, small"):
        settings.connect_copilot(store, "x")
    assert settings.saved(store)["model"] == "small"
    hub.signed_in = False
    with pytest.raises(UserError, match="GitHub không nhận token"):
        settings.connect_copilot(store, "", "github_pat_y")


def test_check_on_the_command_line(hub, store):
    settings.save(store, {"provider": "copilot", "model": "auto", "api_key": ""})
    hub.steps = ["Hello", ("", [("1", "ready", {"color": "red"})]), ("", [("2", "ready", {"color": "red"})])]
    found = settings.check(store)
    assert all(ok for ok, _ in found) and "GitHub Copilot, auto" in found[0][1]


def test_real_sdk_has_what_is_used():
    client = pytest.importorskip("copilot").CopilotClient
    from copilot.session_events import AssistantMessageData, AssistantUsageData, SessionErrorData, SessionIdleData  # noqa: F401
    from copilot.tools import Tool, ToolBinaryResult, ToolResult
    Tool(name="a", description="b", parameters={}, handler=None, skip_permission=True, defer="never")
    ToolResult(text_result_for_llm="a", skip_large_output_processing=True, binary_results_for_llm=[ToolBinaryResult("aa", "image/jpeg", "image", "picture")])
    assert all(hasattr(client, x) for x in ("start", "stop", "force_stop", "ping", "get_auth_status", "list_models", "create_session", "delete_session"))
    assert copilot._new_client("") and copilot._new_client("github_pat_x")
