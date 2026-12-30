# Android car application tests

| Folder | What it is |
|---|---|
| [`tools/ui-match`](tools/ui-match/README.md) | **UI Match**: compares the UI on a device with its Figma design, creates test cases from Figma, and verifies screens |
| [`tools/agent-robot`](tools/agent-robot/README.md) | **agent-robot**: Robot Framework library, an AI agent finds, taps and verifies UI items from a prompt, for items that Appium cannot find reliably |
| `app`, `manual` | The Android apps under test. `manual` is the example for the Figma workflow ([docs](doc/manual-app)) |
| `robot-engine`, `robot-tests`, `robot-tests-manual` | Runs Compose tests with Robot Framework |
| [`doc`](doc/README.md) | Guides for writing and running Compose tests |

## Run UI Match

You need Python 3.11 or later, a JDK, and the Android SDK (`adb` in PATH, or `ANDROID_HOME`). Run these in the root of this repository.

Windows (PowerShell):

```powershell
py -m venv $HOME\ui-match-env
& $HOME\ui-match-env\Scripts\Activate.ps1
pip install .\tools\ui-match
ui-match serve
```

macOS or Linux:

```bash
python3 -m venv ~/ui-match-env
source ~/ui-match-env/bin/activate
pip install ./tools/ui-match
ui-match serve
```

Open http://127.0.0.1:8000 (other computers on your network can open it too, `ui-match serve --local` prevents that). **Open the sample** shows a report without a device or a Figma token. The language is at the top right.

### In the repository of your own app

One folder and one setup, also for your colleagues:

1. Copy the folder [`release/ui-match`](release) into the root of your app's repository.
2. Run the setup: double-click `ui-match\setup.bat` on Windows, or `sh ui-match/setup.sh` on macOS and Linux.

The setup installs UI Match, asks for the Figma token, checks the PC, adds the skill for GitHub Copilot (`.github/skills/figma-to-compose`) and opens the web app.

### By hand


1. `ui-match token "<link of the Figma file>"` stores a Figma token that can only read files.
2. `ui-match doctor` checks the device, the token, Java and the repository, and says how to fix what is missing.
3. `ui-match install-skill` in the repository of your app lets a coding agent do the whole flow.

After `git pull`, run the `pip install` line again. In a new terminal, run the activate line first.

- How to use it and verify a screen: [English](tools/ui-match/docs/GUIDE.md), [Tiếng Việt](tools/ui-match/docs/GUIDE.vi.md)
- All commands and settings: [English](tools/ui-match/README.md), [Tiếng Việt](tools/ui-match/README.vi.md)
