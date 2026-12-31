# Connect your internal LLM

The chat needs a model to understand free sentences and to write tests. Without one it follows fixed steps: read the design, take the
pictures, make the test cases, wait for the approval, run. Only `ui_match/llm` knows about a model.

There is one file to change: **`internal_llm.py`**, next to `setup.bat` in the folder `ui-match`.

1. Fill in `URL` and `MODEL` at the top, and `API_KEY` when there is one. As long as `URL` is empty, the file is off.
2. When the API is not like OpenAI (`…/v1/chat/completions`), change `request_body` (what is sent) and `read_answer` (what comes back).
3. Try it: `ui-match\ui-match.bat llm`. It asks for an answer, for a tool call and for the color of a picture, and says what fails.

| In the file | Change it when |
|---|---|
| `TOOLS = "text"` | the API does not know `tools`. The tools are then described in the prompt and the call is read from the answer |
| `IMAGES = False` | the model cannot see pictures |
| `EXTRA` | the API needs more fields, for example `temperature` |
| `CA_FILE` | the internal network has its own certificate |
| `headers` | there is another header, or a token that expires |
| `send` | there is an SDK, or the answer comes as a stream |

The file is read again for every message, so no restart is needed. A newer kit brings an empty `internal_llm.py`: keep yours, or put it into
the data folder of UI Match (`.ui-match` in your user folder, or `UI_MATCH_DATA`), where it wins over the one in the kit.

An address in the style of OpenAI also works without the file: **Connect LLM** in the chat. `internal_llm.py` wins over it.

The model should have a context of 32,000 tokens or more. With Ollama, raise `num_ctx`: it cuts longer texts without a message.

The code of the app, the names and texts of the design and, for models that see, its pictures are sent to this address. The key and the Figma
token are never sent to the model. Everybody who can open the web app can use the chat, and the agent can change the tests of the app.

## What UI Match checks itself

These rules are code, not requests in a prompt, so they hold for every model (`ui_match/chat/harness.py`, `tools.py`, `files.py`):

| Rule | What happens |
|---|---|
| A person approves | No tool can accept a finding, change a threshold or press Verify. Code for a screen is refused until its test cases are approved |
| The app stays yours | The agent writes only tests, behaviour cases, `screens.yaml` and test libraries in build files. Every other file is refused, and it lists the UI for your coding agent |
| Approval by the agent only when a person allows it | Only **Full access** in the web app allows it; the default is **Ask me**. A model that sees pictures must look at each one first. The report says that the agent approved, and warns about pictures that look wrong. The work ends with a last check, not with a normal run |
| The exam stays the same | Generated files, specs and approvals cannot be changed. A test cannot be deleted or switched off |
| Nothing of yours is lost | A file that you changed must be read again before it is replaced. **Undo** puts back all files that changed after your last message, except those that somebody changed later |
| No going in circles | The same call with the same result is refused the third time. After 5 comparisons of a screen, 8 failed steps or 6 broken builds in a row it stops and says why |
| Not finished too early | When code changed after the last run, the build is broken or the plan is open, the model is sent back once for each reason. The same when it asks for a review without behaviour cases |
| Limited memory | The true state (screens, plan, last run, changed files) goes with every request. Old results are shortened. A request that the model finds too long is sent again, shorter |
| Broken answers | An answer that was cut off is not carried out. A call that was written as text is understood |
| A restart | A chat that waits for you still waits. One that worked stops and offers to go on |

**Download the log of the agent** below the chat gives every step with its time and tokens, as JSON lines. Use it to compare models.
