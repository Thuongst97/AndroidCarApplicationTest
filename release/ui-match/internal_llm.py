"""Connects UI Match to your internal language model (LLM). This is the only file to change.

1. Fill in URL and MODEL. As long as URL is empty, this file is off and the web app uses "Connect LLM".
2. When your API is not like OpenAI, change `request_body` (what is sent) and `read_answer` (what comes back).
3. Try it:   ui-match\\ui-match.bat llm      (macOS, Linux: sh ui-match/ui-match.sh llm)

The file is read again for every message, so UI Match does not have to be started again.
Keep your version when you unpack a newer kit.
"""
import base64
import json
import os
import ssl
import time
import urllib.error
import urllib.request

from ui_match.llm import LLM, LLMError, Reply, ToolCall, parse_json_call, to_plain_messages

# ---- 1. Settings ---------------------------------------------------------------------------------------------------

URL = ""  # the full address, for example "https://llm.internal.example/v1/chat/completions"
MODEL = ""  # for example "internal-large"
API_KEY = os.environ.get("INTERNAL_LLM_KEY", "")  # better in the environment than in this file, which goes into Git

TOOLS = "native"  # "native": the API knows `tools`. "text": it does not, then the tools are described in the prompt
IMAGES = True  # False: the model cannot see pictures
EXTRA = {}  # more fields for every request, for example {"temperature": 0, "max_tokens": 8000}
TIMEOUT = 300  # seconds for one answer
CA_FILE = ""  # certificate of the internal network, for example "C:/certs/internal.pem"


# ---- 2. What is sent, and what comes back ----------------------------------------------------------------------------

def headers():
    """Called for every request, so a token that expires can be fetched here."""
    return {"Content-Type": "application/json", **({"Authorization": f"Bearer {API_KEY}"} if API_KEY else {})}


def request_body(messages, tools):
    """The JSON that is sent.

    messages: a list; each one has
        .role          "system", "user", "assistant" or "tool" (the result of a tool)
        .text          str
        .images        list of JPEG files as bytes
        .tool_calls    of the assistant: each has .id, .name, .args (dict)
        .tool_call_id  of a "tool" message: which call it answers
    tools: [{"name", "description", "parameters": JSON Schema}], or None with TOOLS = "text".
           There are then only the roles system, user and assistant, and no tool_calls.
    """
    body = {"model": MODEL, "messages": [one_message(m) for m in messages], **EXTRA}
    if tools:
        body["tools"] = [{"type": "function", "function": tool} for tool in tools]
    return body


def one_message(m):
    out = {"role": m.role, "content": m.text}
    if m.images:
        out["content"] = [{"type": "text", "text": m.text}]
        out["content"] += [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(i).decode()}} for i in m.images]
    if m.tool_calls:
        out["tool_calls"] = [{"id": c.id, "type": "function", "function": {"name": c.name, "arguments": json.dumps(c.args, ensure_ascii=False)}} for c in m.tool_calls]
    if m.role == "tool":
        out["tool_call_id"] = m.tool_call_id
    return out


def read_answer(data):
    """The JSON that came back -> Reply(text, tool_calls, input_tokens, output_tokens, cut).

    cut: the answer reached its longest length and is not complete."""
    choice = data["choices"][0]
    message, used = choice["message"], data.get("usage") or {}
    calls = []
    for c in message.get("tool_calls") or []:
        args = c["function"].get("arguments") or {}
        calls.append(ToolCall(c["function"]["name"], json.loads(args) if isinstance(args, str) else args, c.get("id") or ""))
    return Reply(text=message.get("content") or "", tool_calls=calls, cut=choice.get("finish_reason") == "length",
                 input_tokens=used.get("prompt_tokens") or 0, output_tokens=used.get("completion_tokens") or 0)


# ---- 3. The rest works for every API over HTTP. To use an SDK instead, change `send` ---------------------------------------

def send(body):
    """Posts the JSON and returns the JSON of the answer. Tries three times when the service is busy."""
    for wait in (2, 5, None):
        request = urllib.request.Request(URL, json.dumps(body).encode(), headers())
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT, context=ssl.create_default_context(cafile=CA_FILE or None)) as answer:
                return json.loads(answer.read())
        except urllib.error.HTTPError as e:
            problem = LLMError(f"{URL} answered {e.code}: {e.read().decode('utf-8', 'replace')[:500]}", e.code)
            if e.code not in (408, 429, 500, 502, 503, 504):
                raise problem from None
        except TimeoutError:
            raise LLMError(f"{URL} did not finish its answer in {TIMEOUT} seconds") from None
        except json.JSONDecodeError:
            raise LLMError(f"{URL} did not answer with JSON. Check URL.") from None
        except OSError as e:
            problem = LLMError(f"Cannot reach {URL}: {getattr(e, 'reason', e)}")
        if wait:
            time.sleep(wait)
    raise problem


class InternalLLM(LLM):
    """What UI Match calls."""
    supports_images = IMAGES

    def chat(self, messages, tools):
        native = TOOLS == "native"
        data = send(request_body(messages if native else to_plain_messages(messages, tools), tools if native else None))
        try:
            reply = read_answer(data)
        except (KeyError, IndexError, TypeError, AttributeError, ValueError) as e:
            raise LLMError(f"read_answer in internal_llm.py does not fit this answer ({type(e).__name__}: {e}): {json.dumps(data, ensure_ascii=False)[:800]}") from None
        if not native:
            call, words = parse_json_call(reply.text)
            if call:
                reply.text, reply.tool_calls = words, [call]
        return reply
