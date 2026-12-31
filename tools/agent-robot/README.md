# agent-robot

A Robot Framework library that tests an Android app from prompts. An AI agent reads the screen, finds what you describe, taps it and checks the result.

Use it where Appium is not stable, for example when an item has only an xpath and that xpath changes with every build. It works next to your AppiumLibrary tests.

[Tiếng Việt](README.vi.md) · [Connect the LLM of your company](docs/CUSTOM_LLM.md)

```robot
*** Settings ***
Library    AgentRobot

*** Test Cases ***
Raise The Temperature
    Agent Do    On the home screen, find the Climate app and open it.
    ...         Then tap the button that raises the driver temperature once.
    ...         The driver temperature must be higher than before.
```

## Start

You need Python 3.11 or later and `adb`. Install it into the Python that runs your Robot tests:

- From a release (the folder `release/agent-robot`, or `agent-robot-….zip`): double-click `setup.bat` on Windows, or `sh setup.sh` on macOS and Linux. If your tests use a virtual environment, give its Python: `setup.bat C:\path\to\venv\Scripts\python.exe`.
- From the source, in the root of the repository: `pip install ./tools/agent-robot`

Then, in the folder of your tests:

1. `agent-robot init` creates `agent-robot.yaml`, `company_llm.py` and `climate.robot`.
2. Put your model into `agent-robot.yaml`. For a model with its own API, see [Connect the LLM of your company](docs/CUSTOM_LLM.md).
3. `agent-robot doctor` checks the device and the model, and says what is wrong.
4. `robot --outputdir results climate.robot`

`log.html` shows every step: what the agent saw, what it did and why.

## Keywords

| Keyword | What it does |
|---|---|
| `Agent Do    <task>` | Does the whole task and checks the result that the task asks for |
| `Agent Click    <item>` | Finds one item and taps it. Replaces a click on an unstable xpath |
| `Agent Find    <item>` | Finds one item and returns `x`, `y`, `bounds`, `text`, `id`, … without a tap |
| `Agent Verify    <statement>` | Fails unless the statement is true on the screen. The agent cannot tap here |
| `Agent Get    <question>` | Returns a value from the screen, so that Robot Framework can compare it |
| `Open App    <package>`, `Press Device Key    home` | A known start, without AI |

A test fails with `FAILED:` when the app is wrong and with `BLOCKED:` when the agent could not test it, for example because the item is not there.

Which one to use: for exact values, let the agent read and let Robot Framework compare (`Agent Get` and `Should Be Equal`). One `Agent Click` needs fewer model calls than an `Agent Do`, and is easier to repeat.

### In your Robot test system

1. Unzip the release and run the setup with the Python of that system, or add the package to its installation: `pip install agent-robot/agent_robot-<version>-py3-none-any.whl`.
2. Put `agent-robot.yaml` (and `company_llm.py`, if you use it) next to your suites, or anywhere and set the environment variable `AGENT_ROBOT_CONFIG` to its path. Keys come from environment variables.
3. Add `Library    AgentRobot` to a suite or to your shared resource file. Your runner and your `robot` command stay as they are. The screenshots are in the output folder, next to `log.html`.

### Several items that look the same

Say in which row or place the item is: `Agent Click    the delete button of Profile2`, or `the third delete button from the top`. The agent gets the text beside each icon and its place in the column, and a second picture shows every icon without a name enlarged. When only the picture shows that (no id, text or description), the model must be able to see pictures.

## In an existing Appium test

Replace only the unstable line:

```robot
Open Application    http://127.0.0.1:4723    platformName=Android    automationName=UiAutomator2
Click Element       id=com.car:id/open_menu
Agent Click         the seat heating icon of the driver
Element Should Be Visible    id=com.car:id/seat_level
```

Android allows only one UI Automator connection at a time. With `tree: auto`, the agent reads the device tree from the open Appium session, so both work together. Taps and screenshots go through adb. The Appium session and `agent-robot.yaml` must use the same device. With uiautomator2 installed, open the Appium session before the first agent keyword of the test.

## How it works

1. Take a screenshot and the device tree. Every useful element gets a number, also in the picture.
2. The model gets the task, the list and the picture, and answers with one tool call, for example `tap(element=12)`.
3. The tool runs, the agent looks again, and tells the model what changed.
4. The model ends with `finish`. Its proof must be texts that really were in the device tree, otherwise the answer goes back to it.

Tools: `tap`, `tap_xy`, `long_press`, `swipe`, `scroll`, `type_text`, `press_key`, `wait`, `list_apps`, `open_app`, `adb_shell`. In `Agent Click`, `Find`, `Verify` and `Get`, the model has only `scroll` and `wait`.

`adb_shell` allows only commands that read, such as `getprop` and `dumpsys`. `agent.adb_allow` replaces that list, `["*"]` allows everything, `[]` removes the tool.

| Folder | Content |
|---|---|
| `AgentRobot/llm` | The model. The only part to change for another LLM |
| `AgentRobot/prompts` | The rules for the agent |
| `AgentRobot/tools.py` | The tools that the model can call |
| `AgentRobot/device` | adb, device tree, screenshot |
| `AgentRobot/agent.py`, `library.py`, `cli.py` | The loop, the Robot keywords, the command line |
| `demo-app` (only in the repository) | A small climate app in three builds, to try the agent: two layouts, and one with a bug |

## Settings

`agent-robot.yaml` is searched in the current folder and the folders above it, or give it: `Library    AgentRobot    config=${CURDIR}/agent-robot.yaml    serial=emulator-5554`. `${NAME}` in the file is an environment variable.

| Setting | Meaning |
|---|---|
| `device.serial` | Only when several devices are connected |
| `device.display`, `device.screenshot_display` | Another screen of the car. `adb shell dumpsys SurfaceFlinger --display-id` lists the numbers for the screenshot |
| `device.tree` | `auto`: Appium while a session is open, else uiautomator2 when installed, else adb |
| `agent.max_steps`, `agent.timeout` | Limits for one keyword. Also as arguments: `Agent Do    …    max_steps=40` |
| `agent.settle` | Seconds to wait after an action |
| `agent.max_side`, `agent.coordinates` | Size of the picture, and how the model counts positions (`image` or `"1000"`) |
| `agent.instructions` | What a new tester would need to know about the app. Added to every prompt |

`pip install uiautomator2` adds a faster device tree that also works while the screen is animating, and typing in every language. It installs a helper on the device. `AGENT_ROBOT_ADB` is for computers where adb has another name.

Try a prompt without Robot Framework:

```
agent-robot screen --save screen.jpg
agent-robot do "Open Climate and raise the driver temperature"
agent-robot find "the plus button of the driver"
```

## Good to know

- Screenshots and screen texts go to the model that you configure.
- A model can be wrong. The check of the proof stops invented texts, not every wrong conclusion. For exact values use `Agent Get` with `Should Be Equal`.
- Without a picture (`images: false`), the agent cannot judge colors or icons that have no text.

## Tests of the library

```
pip install -e "./tools/agent-robot[test]"
cd tools/agent-robot && pytest
```

## Make a release

```
python tools/agent-robot/release/make_release.py
```

It runs the tests, builds the package, installs it into an empty environment, tries it there, and only then writes `release/agent-robot` and `release-zip/agent-robot-<version>.zip`. Commit `release/agent-robot`.

Before a new release, raise `__version__` in `AgentRobot/__init__.py` and add the changes to `CHANGELOG.md`. The tool stops if you forget it, because pip does not install a changed package with an old version number.

For PCs without PyPI, add all libraries to the zip: `--offline --platform win_amd64 --python 3.13`. The platform and the Python version must be those of the PCs. Without them, it is for a PC like yours.
