# Releases

- [`agent-robot/`](agent-robot/README.md): Robot Framework library, an AI agent that clicks and verifies Android UI from a prompt. Run its `setup.bat` or `setup.sh`. Made with `python tools/agent-robot/release/make_release.py`.
- UI Match: everything below.

## UI Match

Everything an app team needs. Nothing here has to be built first.

| Folder | What it is |
|---|---|
| [`ui-match/`](ui-match) | The tool, with its setup |
| [`skills/figma-to-compose/`](skills/figma-to-compose/SKILL.md) | Skill: from a Figma design to tests, Compose UI and report |
| [`skills/figma-test-cases/`](skills/figma-test-cases/SKILL.md) | Skill: only test cases, pictures and icons from Figma, with a review, no UI code |
| [`skills/figma-sync-design/`](skills/figma-sync-design/SKILL.md) | Skill: find what changed in Figma, update tests and UI |
| [`skills/figma-export-assets/`](skills/figma-export-assets/SKILL.md) | Skill: export icons and pictures from Figma |

## Install

1. Copy the folder `ui-match` into the root of the app's repository, next to `settings.gradle`.
2. Run the setup:
   - Windows: double-click `ui-match\setup.bat`
   - macOS, Linux: `sh ui-match/setup.sh`

The setup installs the tool and the skills (`.github/skills/`), asks for the Figma token, checks `adb` and Java, and opens
the web app. You need Python 3.11 or later, a JDK and the Android SDK.

Then ask Copilot in agent mode: `/figma-to-compose <Figma link> <how the screen should behave>`.

If the repository also uses Claude Code, Cursor, Gemini or `.agents`, the setup adds the skill there, too.

## For maintainers

This folder is generated. After a change, raise the version in `tools/ui-match/pyproject.toml`, because pip skips a version that is
already installed, and run `python tools/ui-match/kit/make_kit.py release --folder`.
