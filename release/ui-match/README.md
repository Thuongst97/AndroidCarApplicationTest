# UI Match in this repository

UI Match compares the UI on a device with its Figma design. This folder installs it on your PC. [Tiếng Việt](README.vi.md)

## Set up

1. Put this folder, `ui-match`, into the root of the Android app's repository, next to `settings.gradle`.
2. Run the setup:
   - Windows: double-click `ui-match\setup.bat`
   - macOS, Linux: `sh ui-match/setup.sh`

It installs UI Match in its own environment, asks for the Figma token, checks `adb` and Java, adds the skill for GitHub Copilot
(`.github/skills/`) and other coding agents of the repository,
and opens the web app. Its first page is a chat: paste a Figma link and the agent does the rest. To let it write tests, fill in `internal_llm.py`, see [CUSTOM_LLM.md](CUSTOM_LLM.md). You need Python 3.11 or later, a JDK and the Android SDK.

Commit this folder and the skill folder. Your colleagues then only run the setup, once on each PC.

## Every day

| | Windows | macOS, Linux |
|---|---|---|
| Open the web app | double-click `ui-match\ui-match.bat` | `sh ui-match/ui-match.sh` |
| Only this computer may open it | `ui-match\ui-match.bat serve --local` | `sh ui-match/ui-match.sh serve --local` |
| Other commands | `ui-match\ui-match.bat --help` | `sh ui-match/ui-match.sh --help` |

**Update:** replace the `.whl` file in this folder, delete the old one, and run the setup again.

**No access to PyPI:** use a kit that was made with `--offline`. It has a `wheels` folder, and the setup then needs no internet.
This kit is about 180 MB, so share it as a file and leave `wheels` out of Git.
