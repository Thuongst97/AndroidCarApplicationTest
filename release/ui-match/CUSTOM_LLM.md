# Connect the LLM of your company

The chat needs a model to understand free sentences and to write code. Without one it follows fixed steps: read the design, take the
pictures, make the test cases, wait for the approval, run. Only `ui_match/llm` knows about a model.

| Your model | What to do |
|---|---|
| Has an OpenAI style address (`…/v1/chat/completions`): company gateway, vLLM, Ollama | **Connect LLM** in the chat: address, model, key. No code |
| The same, but with a special header, token or field | `company_llm.py` with a subclass of `OpenAICompatibleLLM` |
| Any other API | `company_llm.py` with `PromptLLM` and one method, `ask` |
| Has its own tool calling in another format | `company_llm.py` with `LLM` and one method, `chat` |

**Connect LLM** tries the model before it saves it, and finds out whether it can call tools and see pictures. The model should have a context
of 32,000 tokens or more. With Ollama, raise `num_ctx`: it cuts longer texts without a message.

The code of the app, the names and texts of the design and, for models that see, its pictures are sent to this address. The key and the Figma
token are never sent to the model. Everybody who can open the web app can use the chat, and the agent can change files of the app.

## The file `company_llm.py`

Put it into the data folder of UI Match: `.ui-match` in your user folder, or the folder in `UI_MATCH_DATA`. It needs a class `CompanyLLM` and wins over the
address in the web app. It is read again for every message, so no restart is needed.

A token that expires, or other fields:

```python
from ui_match.llm import OpenAICompatibleLLM

class CompanyLLM(OpenAICompatibleLLM):
    def __init__(self):
        super().__init__("https://llm.company.example/v1", "company-large", images=True, extra_body={"temperature": 0}, ca_file="C:/certs/company.pem")

    def build_headers(self):                       # called for every request
        return {**super().build_headers(), "Authorization": f"Bearer {get_token()}"}
```

`read_reply(data)` can be replaced in the same way when the answer looks different.

Any other API that returns text:

```python
from ui_match.llm import PromptLLM

class CompanyLLM(PromptLLM):
    supports_images = True

    def ask(self, messages):
        # message.role: "system", "user" or "assistant"; message.text: str; message.images: list of JPEG bytes
        return company_sdk.ask([(m.role, m.text, m.images) for m in messages])
```

Own tool calling:

```python
from ui_match.llm import LLM, Reply, ToolCall

class CompanyLLM(LLM):
    supports_images = True

    def chat(self, messages, tools):
        # tools: [{"name", "description", "parameters": JSON Schema}]
        # The result of a call is a message with role "tool" and the same id in .tool_call_id
        answer = ...
        return Reply(text="", tool_calls=[ToolCall("read_design", {"link": "https://…"}, id="1")], input_tokens=0, output_tokens=0)
```

Raise `LLMError("…")` when the service gives no answer. The text is shown in the chat, so do not put a key into it.

## What UI Match checks itself

These rules are code, not requests in a prompt, so they hold for every model (`ui_match/chat/harness.py`, `tools.py`, `files.py`):

| Rule | What happens |
|---|---|
| A person approves | No tool can accept a finding, change a threshold or press Verify. Code for a screen is refused until its test cases are approved |
| Approval by the agent only when a person allows it | Only **Bypass permission** in the web app allows it; the default is **Permission grant**. A model that sees pictures must look at each one first. The report says that the agent approved, and warns about pictures that look wrong. The work ends with a last check, not with a normal run |
| The exam stays the same | Generated files, specs and approvals cannot be changed. A test cannot be deleted or switched off |
| Nothing of yours is lost | A file that you changed must be read again before it is replaced. **Undo** puts back all files that changed after your last message, except those that somebody changed later |
| No going in circles | The same call with the same result is refused the third time. After 5 comparisons of a screen, 8 failed steps or 6 broken builds in a row it stops and says why |
| Not finished too early | When code changed after the last run, the build is broken or the plan is open, the model is sent back once for each reason. The same when it asks for a review without behaviour cases |
| Limited memory | The true state (screens, plan, last run, changed files) goes with every request. Old results are shortened. A request that the model finds too long is sent again, shorter |
| Broken answers | An answer that was cut off is not carried out. A call that was written as text is understood |
| A restart | A chat that waits for you still waits. One that worked stops and offers to go on |

**Download the log of the agent** below the chat gives every step with its time and tokens, as JSON lines. Use it to compare models.
