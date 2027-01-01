# UI Match

Compares the UI of an Android app on a device with its Figma design, and says exactly which element differs and by how
much. It runs on your PC and only calls Figma, and the LLM that you connect. [Tiếng Việt](README.vi.md)

- **The chat**: `ui-match serve` opens it. Paste a Figma link; the agent finds the screens, makes the test cases, waits for your approval, writes the tests, runs them and lists what your coding agent has to build. [How it works](docs/GUIDE.md#the-chat-one-link-the-agent-does-the-rest), [connect your LLM](docs/CUSTOM_LLM.md)
- **How to use it, and how to verify a screen: [docs/GUIDE.md](docs/GUIDE.md)**
- The skills for coding agents: [figma-to-compose](ui_match/skills/figma-to-compose/SKILL.md), [figma-test-cases](ui_match/skills/figma-test-cases/SKILL.md), [figma-sync-design](ui_match/skills/figma-sync-design/SKILL.md) and [figma-export-assets](ui_match/skills/figma-export-assets/SKILL.md)
- The format of `ui-match/screens.yaml`: [screens-yaml.md](ui_match/skills/figma-to-compose/references/screens-yaml.md)

## Install

Needs Python 3.11 or later, a JDK, and `adb` in PATH (or `ANDROID_HOME`).

**In the repository of your app** (recommended): copy the folder [`release/ui-match`](../../release/ui-match)
into the root of the app's repository, and run the setup. Colleagues pull the repository and only run the setup.

| Windows | macOS, Linux |
|---|---|
| double-click `ui-match\setup.bat` | `sh ui-match/setup.sh` |

It installs UI Match in its own environment, asks for the Figma token, checks the PC, adds the skill for the coding agent and opens the
web app. After that: double-click `ui-match\ui-match.bat`, or `sh ui-match/ui-match.sh`. For PCs without access to PyPI, make the kit with
`--offline`, on the same operating system and version of Python. Details: [kit/README.md](kit/README.md).

**By hand**, in a [new environment](../../README.md#run-ui-match):

```bash
pip install .                                 # in this folder; with the kit: pip install <the .whl file in it>
ui-match token "https://www.figma.com/design/..."   # type the token yourself; it goes to the database of UI Match
ui-match setup                                # in the root of the app's repository: token, checks, skill, web app
ui-match doctor
ui-match serve                                # http://127.0.0.1:8000
```

The token needs `file_content:read`; add `file_metadata:read` for the free check of `ui-match updates`. If `ui-match` is not found, use `python -m ui_match`.

### Install the skill

Run it in the root of the app's repository:

| Agent | Command |
|---|---|
| GitHub Copilot (`.github/skills`) | `ui-match install-skill` |
| Claude Code, Codex, Cursor, Gemini | `ui-match install-skill --agent claude` (`codex`, `cursor`, `gemini`) |
| Another one that reads `.agents/skills` | `ui-match install-skill --agent agents` |
| Has its own skills folder | `ui-match install-skill --dir <folder>` |
| Has no skills, but reads `AGENTS.md` | `ui-match install-skill --agents-md` |

## Commands

| Command | Does |
|---|---|
| `setup` | Prepares a repository: token, checks, skill, web app |
| `serve` | Opens the web app, also for other computers on the network. `--local` keeps it to this computer |
| `pick <link> [name=node ...]` | One link of a large design: lists its screens for the agent, and takes the chosen ones ([guide](docs/GUIDE.md#one-link-the-agent-generates-you-review)) |
| `cases <link>...` or `cases <file>` | Starts from Figma alone: test cases with reference pictures, tests and empty screens ([guide](docs/GUIDE.md#test-cases-from-figma-first)) |
| `sync` | Downloads the designs and writes the specs to the repository |
| `gen` | Generates the tag files and the capture tests |
| `status` | State and next step of each screen |
| `changes` | What the designer changed since the verified version |
| `run` | Draws the screens on this computer with Robolectric, runs their behaviour tests, compares, creates a report |
| `verify` | Clean build, runs everything again, checks that nothing generated or confirmed was changed, runs the existing tests |

`run` needs no device, no emulator and no APK ([guide](docs/GUIDE.md#without-a-device-robolectric)). `run --on-device` uses a device, `run --open` shows
the result in the web app. `verify` uses a device, `verify --robolectric` needs none and the report says so.

`--screen <id>` limits a command to one screen, `--json` prints JSON, `--out <folder>` saves the report as HTML and JSON. `UI_MATCH_LANG=en`
gives messages in English. Exit codes of `run` and `verify`: 0 PASS, 1 FAIL, 2 ERROR.

With several devices, use `--all-devices` or repeat `--device <serial>`. They run at the same time after one build, and the worst result
counts. The JSON is then `{"result", "report_url", "runs": [...]}`.

### A test machine for the team

Run UI Match on one PC, reach the devices over the network, and open the web app from any other computer:
[guide](docs/GUIDE.md#a-test-machine-for-the-team).

Commit `ui-match/` and the generated files. After a colleague's change, press **Reload from repository** in Settings.

## How the score is made

- With a Figma spec it counts criteria: presence, x, y, width, height, text, font size, weight, colour, corner radius, and how much its
  picture looks the same. With only an image it counts
  cells of 16 × 16 px. The two scores cannot be compared with each other.
- PASS: at least 95% and no open High difference. The thresholds are in **Settings**.
- The picture of an element is compared at its own place on each side, without the elements inside it. Below 95% it is a High difference, and Medium for a bare text, where only the font can differ. A wrong color is High too. So a wrong icon or color fails the screen. What is drawn on it, such as an icon, is also compared alone, in shape and color, and the lower of the two counts, because an icon covers only a few percent of its button.
- An icon and a label under one `testTag` count as one text. To have the icon compared, give it its own `#name` in Figma and its own `testTag`.
- Use a Figma picture with at least as many pixels as the device. In a smaller one, similar icons and thin borders look the same.
- The corner radius comes from Figma, or is measured in the image when an older spec does not have it. On the device it is measured in the image.
- Not compared: shadows, borders, font family and line spacing. They only show in the picture.
- What cannot be measured is listed as not checked, and never counts as passed.

## Security and limits

- The server listens on every network interface, and refuses requests from other websites. Everyone on the network can open it, without a
  password: they can control the devices, start runs and approve. Use it only on a network you trust, or start it with `serve --local`.
- Data stays in `~/.ui-match` (or `data/` in a source checkout, which Git ignores).
- The Figma token is in `ui-match.db` in that folder, as plain text, so everyone who uses this server shares it. Whoever has the file can read what the token
  can read: give it only `file_content:read` and `file_metadata:read`, and do not commit or send that file. `FIGMA_TOKEN` in the environment comes first.
- `verify` finds edits of files and settings. It cannot stop a program with full access to the PC that also edits the database, so a
  person always approves last. Look at `ui-match/approvals.json` in code review.
- A quick capture only reads the main display, without font sizes and colours.
- An app that runs as another user than 0 (Android Automotive) needs `adb root`.

## Development

```bash
pip install -e ".[test]"
python -m playwright install chromium   # for the tests of the web pages; without it they are skipped
python -m pytest
```

The source text of the web app is Vietnamese, the English is in `ui_match/locales/en.json`; a test fails when a translation is missing. The tests use
a fake Figma and a fake device. The live screen uses the server part of scrcpy (Apache 2.0): [vendor](ui_match/vendor/README.md).

Open source software in UI Match and its licenses: [docs/THIRD_PARTY.md](docs/THIRD_PARTY.md).
