# Connect the LLM of your company

Only `AgentRobot/llm` knows about a model. The agent, the tools and the keywords do not change. You do not edit the library: your code is one file next to `agent-robot.yaml`.

| Your model | What to do |
|---|---|
| Has an OpenAI style address (`…/v1/chat/completions`) | Only settings, no code |
| The same, but with a special header, token or field | A small subclass of `OpenAICompatibleLLM` |
| Any other API | `PromptLLM` with one method, `ask` |
| Has its own tool calling in another format | `LLM` with one method, `chat` |

After each change run `agent-robot doctor`. It sends a red picture and one tool to the model and says what does not work.

## 1. Only settings

```yaml
llm:
  base_url: https://llm.company.example/v1
  model: company-vision-large
  api_key: ${LLM_API_KEY}
  tools: native      # "prompt" when tool calling is not supported
  images: true       # false when the model cannot see pictures
  headers: {X-Team: hmi-test}
  extra_body: {temperature: 0}
  ca_file: C:/certs/company.pem
```

With `tools: prompt`, the tools are described in the prompt and the model answers with JSON. That works with models that can only write text.

## 2. A token that expires, or other fields

```python
# company_llm.py
from AgentRobot.llm import OpenAICompatibleLLM

class CompanyLLM(OpenAICompatibleLLM):
    def build_headers(self):                       # called for every request
        return {**super().build_headers(), "Authorization": f"Bearer {get_token()}"}

    def build_body(self, messages, tools):
        return {**super().build_body(messages, tools), "project": "hmi"}
```

```yaml
llm:
  class: company_llm.py:CompanyLLM
  base_url: https://llm.company.example/v1
  model: company-vision-large
```

`read_reply(data)` can be replaced in the same way when the answer looks different.

## 3. Any other API

`agent-robot init` creates `company_llm.py` with this class. Change `ask`: send the messages, return the text.

```python
from AgentRobot import PromptLLM

class CompanyLLM(PromptLLM):
    supports_images = True

    def __init__(self, url, token=""):             # the settings next to `class`
        self.url, self.token = url, token

    def ask(self, messages):
        # message.role: "system", "user" or "assistant"
        # message.text: str, message.images: list of JPEG bytes
        return company_sdk.ask(self.url, self.token, [(m.role, m.text, m.images) for m in messages])
```

Every setting next to `class` becomes an argument of `__init__`.

## 4. Own tool calling

```python
from AgentRobot import LLM, Reply, ToolCall

class CompanyLLM(LLM):
    supports_images = True

    def chat(self, messages, tools):
        # tools: [{"name", "description", "parameters": JSON Schema}]
        # An assistant message has .tool_calls. The result is a message with
        # role "tool" and the same id in .tool_call_id.
        answer = ...
        return Reply(text="why", tool_calls=[ToolCall("tap", {"element": 3}, id="1")],
                     input_tokens=0, output_tokens=0)
```

## When something is wrong

- Raise `LLMError("…")` when the service gives no answer. The text is shown in the report, so do not put a key into it.
- The model taps next to the item with `tap_xy`: try `agent.coordinates: "1000"`.
- The model does too much or too little: add the knowledge about your app to `agent.instructions`. To change the rules themselves, edit the files in `AgentRobot/prompts`.
- Slow: a smaller `agent.max_side`, or `Agent Click` instead of a long `Agent Do`.
