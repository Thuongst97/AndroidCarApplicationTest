"""Any service with an OpenAI style /chat/completions endpoint.

That covers most company gateways, vLLM, Ollama, LM Studio, LiteLLM and llama.cpp.
Uses only the standard library.
"""
from __future__ import annotations

import base64
import json
import ssl
import time
import urllib.error
import urllib.request

from .base import LLMError, Message, PromptLLM, Reply, ToolCall

RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}


class OpenAICompatibleLLM(PromptLLM):
    """
    base_url: address up to and including the version, such as http://localhost:11434/v1
    tools: "native" uses the model's tool calling, "prompt" describes the tools in the prompt
    extra_body: more fields for the request, such as {"temperature": 0}
    """

    def __init__(self, base_url: str, model: str, api_key: str = "", tools: str = "native",
                 images: bool = True, headers: dict | None = None, extra_body: dict | None = None,
                 timeout: float = 300, retries: int = 3, ca_file: str = ""):
        if tools not in ("native", "prompt"):
            raise ValueError(f'llm.tools must be "native" or "prompt", not "{tools}"')
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model = model
        self.api_key = api_key
        self.native_tools = tools == "native"
        self.supports_images = images
        self.headers = headers or {}
        self.extra_body = extra_body or {}
        self.timeout = float(timeout)
        self.retries = int(retries)
        self.ssl_context = ssl.create_default_context(cafile=ca_file or None)

    # Methods to change in a subclass when the gateway is a little different.

    def build_headers(self) -> dict:
        """Called for every request, so a short-lived token can be fetched here."""
        headers = {"Content-Type": "application/json", **self.headers}
        if self.api_key:
            headers.setdefault("Authorization", f"Bearer {self.api_key}")
        return headers

    def build_body(self, messages: list[Message], tools: list[dict] | None) -> dict:
        body = {"model": self.model, "messages": [self.encode(m) for m in messages], **self.extra_body}
        if tools:
            body["tools"] = [{"type": "function", "function": t} for t in tools]
        return body

    def read_reply(self, data: dict) -> Reply:
        try:
            message = data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError):
            raise LLMError(f"The answer has no choices[0].message: {json.dumps(data)[:500]}") from None
        usage = data.get("usage") or {}
        return Reply(text=message.get("content") or "", cut=data["choices"][0].get("finish_reason") == "length",
                     tool_calls=[self.decode_call(c) for c in message.get("tool_calls") or []],
                     input_tokens=usage.get("prompt_tokens") or 0,
                     output_tokens=usage.get("completion_tokens") or 0)

    # The rest rarely needs a change.

    def chat(self, messages: list[Message], tools: list[dict]) -> Reply:
        if not self.native_tools:
            return super().chat(messages, tools)
        return self.read_reply(self.post(self.build_body(messages, tools)))

    def ask(self, messages: list[Message]) -> Reply:
        return self.read_reply(self.post(self.build_body(messages, None)))

    @staticmethod
    def encode(m: Message) -> dict:
        out: dict = {"role": m.role, "content": m.text}
        if m.images:
            out["content"] = [{"type": "text", "text": m.text}] + [
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(i).decode()}}
                for i in m.images]
        if m.tool_calls:
            out["tool_calls"] = [
                {"id": c.id, "type": "function",
                 "function": {"name": c.name, "arguments": json.dumps(c.args, ensure_ascii=False)}}
                for c in m.tool_calls]
        if m.role == "tool":
            out["tool_call_id"] = m.tool_call_id
        return out

    @staticmethod
    def decode_call(call: dict) -> ToolCall:
        function = call.get("function") or {}
        args = function.get("arguments") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                args = {}  # the agent then answers which arguments are missing
        return ToolCall(function.get("name", ""), args if isinstance(args, dict) else {}, call.get("id") or "")

    def post(self, body: dict) -> dict:
        payload = json.dumps(body).encode()
        for attempt in range(self.retries + 1):
            request = urllib.request.Request(self.url, payload, self.build_headers())
            try:
                with urllib.request.urlopen(request, timeout=self.timeout, context=self.ssl_context) as response:
                    return json.loads(response.read())
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")[:500]
                error = LLMError(f"{self.url} answered {e.code}: {detail}", e.code)
                if e.code not in RETRY_STATUS:
                    raise error from None
            except json.JSONDecodeError:
                raise LLMError(f"{self.url} did not answer with JSON. Check the address.", 200) from None
            except TimeoutError:  # it would write the same long answer again
                raise LLMError(f"{self.url} did not finish its answer in {self.timeout:.0f} seconds") from None
            except OSError as e:  # no connection, TLS
                error = LLMError(f"Cannot reach {self.url}: {getattr(e, 'reason', e)}")
            if attempt < self.retries:
                time.sleep(2 ** attempt)
        raise error
