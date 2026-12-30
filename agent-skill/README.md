# figma-compose-tdd

A **GitHub Copilot agent skill** (`SKILL.md`, Agent Skills format) that makes Copilot build an
Android Jetpack Compose feature from a Figma design, **test-first**, with two human gates. It works
in Copilot Chat agent mode (VS Code, Visual Studio), Copilot CLI and the Copilot cloud agent, and
also in Claude Code, Codex, Cursor and other tools that read `SKILL.md`.

```
Figma ─▶ 1 Plan (UX spec, tag contract, acceptance checks)
      ─▶ 2 Contract + stub screens
      ─▶ 3 Compose UI tests, red          ──▶ 🧑 owner reviews ─▶ 🔒 tests locked
      ─▶ 4 Implement until all locked tests are green
      ─▶   Run through Robot Framework (report.html / log.html with video, logcat, screenshots)
      ─▶ 5 Verify UI: pixel diff of app screenshots vs Figma frames
      ─▶ 6 Report (RESULTS.md, PR)        ──▶ 🧑 owner's final review
```

After the lock the agent may not change the tests (`test-lock.py check` fails if it does), so
"green" means the app meets the spec the human approved, not tests bent to fit the code.

## Install for GitHub Copilot

```bash
cd <your Android repository>
npx figma-compose-tdd install        # → .github/skills/figma-compose-tdd/ + .github/instructions/
git add .github && git commit -m "Add figma-compose-tdd Copilot skill"
```

Committed in the repository, the skill reaches everyone on the team and the Copilot cloud agent.
It installs two things:

| Path | What |
|---|---|
| `.github/skills/figma-compose-tdd/` | the skill: `SKILL.md`, scripts, Robot engine, templates |
| `.github/instructions/figma-compose-tdd-locked-tests.instructions.md` | Copilot custom instructions with `applyTo` on `src/androidTest/**`, `TestTags.kt`, `tests.lock.json`: Copilot keeps locked tests unchanged in every chat, not only when the skill runs |

Other options:

| Command | Installs into |
|---|---|
| `npx figma-compose-tdd install -g` | `~/.copilot/skills/` (personal, all repositories) |
| `npx figma-compose-tdd install -a claude` / `-a agents` / `-a codex,cursor,windsurf,gemini` | those tools' folders |
| `npx figma-compose-tdd install -d <skills folder>` | any other folder |
| `npx figma-compose-tdd list` | where it is installed and which version |
| `npx figma-compose-tdd install --force` | update to this version |
| `npx figma-compose-tdd uninstall` | remove (only files that belong to this skill) |

Copilot also reads `.claude/skills` and `.agents/skills`; install into only one of them for Copilot,
or the skill shows twice.

Then, once per machine:

```bash
pip install -r .github/skills/figma-compose-tdd/engine/requirements.txt Pillow
python .github/skills/figma-compose-tdd/scripts/doctor.py
```

Add the **Figma MCP server** to Copilot (VS Code: *MCP: Add Server*, or `.vscode/mcp.json`; cloud
agent: repository settings → Copilot → MCP) so it can read the design. Without it, give Copilot PNG
exports of the frames and the token list.

## Use

In Copilot Chat (**Agent** mode) or Copilot CLI:

> /figma-compose-tdd https://www.figma.com/design/…  module app, package com.acme.shop

or just "Implement this Figma design test-first: <URL>": Copilot picks the skill from its
description. Copilot asks before running terminal commands; the skill does not pre-approve `shell`.
It stops twice: for you to review and approve the tests (then it locks them), and for the final review.

**Copilot cloud agent:** it runs in GitHub Actions without an Android emulator, so it can do phases
1–3 (plan, stubs, tests) and the implementation, but the test runs need a device. Run phases 3–5 locally,
or add an emulator to `.github/workflows/copilot-setup-steps.yml` (e.g. `reactivecircus/android-emulator-runner`).

## What is inside

```
figma-compose-tdd/
├── SKILL.md                     the workflow Copilot follows (6 phases, 2 gates, rules)
├── references/                  read by the agent when a phase needs it
│   ├── figma.md                 reading Figma with few MCP calls, Figma → spec mapping
│   ├── test-standard.md         rule / robot / contract layers, naming, gestures, timing, fixes
│   ├── devices.md               run modes, screen size, headless emulators
│   └── *.template.md            UX_SPEC, TEST_PLAN, RESULTS skeletons
├── scripts/
│   ├── doctor.py                checks Python packages, adb, device
│   ├── scaffold.py              adds the test framework, app test layer, robots, tags, Robot config, docs
│   ├── test-lock.py             lock / check / diff of the approved tests
│   ├── run-robot.sh / .ps1      runs the Compose tests through Robot Framework
│   ├── pull-evidence.py         pulls the screenshots the tests saved on the device
│   └── ui-diff.py               app screenshots vs Figma frames, diff images + report.md
├── engine/ComposeRobot/         Robot Framework parser + library for Compose instrumentation tests
└── templates/                   Kotlin test framework and per-screen templates
```

### The Compose test framework (added by `scaffold.py`)

- `AppComposeRule`: one rule for every test: app theme, fixed font scale, screenshot on failure,
  evidence screenshots, rotary/D-pad helpers, slow-motion "observe" mode for recordings.
- `ScreenContractTest`: per-screen checks for free: dark/light/max-font render (+ screenshot gallery),
  accessible labels, minimum touch target, focus reachability, required tags.
- `BaseRobot` + one robot per screen: tests read as `rule.home { swipeFeaturedLeft(); assertActiveDot(1) }`.

### The Robot Framework engine

`run-robot.sh robot-tests-app` lists the tests inside the androidTest APK, turns each test class
into a Robot suite, runs each test in its own instrumentation with screen recording, and writes
Robot's `report.html` / `log.html` with the video, logcat, instrumentation output and screenshots
of every test. Standard Robot options work: `--include Smoke`, `--test "*cart*"`, `--rerunfailed`.
Tests that pass on retry are tagged `flaky`.

## Requirements

- Node ≥ 18 (installer only), Python ≥ 3.9, Android SDK platform-tools (`adb`), an emulator or device.
- Android project with Jetpack Compose. Test dependencies are printed by `scaffold.py`.

## Security and privacy

The package contains no telemetry and makes no network calls. The installer only copies files
into the folders listed above and never deletes a folder that does not contain this skill.

## License

MIT

---

## Hướng dẫn nhanh (Tiếng Việt)

1. Trong repo Android: `npx figma-compose-tdd install` → skill vào `.github/skills/figma-compose-tdd/`, kèm file instructions của Copilot giữ nguyên test đã khoá. Commit thư mục `.github` để cả team và Copilot cloud agent dùng được.
2. Cài Python package: `pip install -r .github/skills/figma-compose-tdd/engine/requirements.txt Pillow`, chạy `python .github/skills/figma-compose-tdd/scripts/doctor.py`.
3. Thêm Figma MCP server cho Copilot.
4. Trong Copilot Chat (Agent mode): `/figma-compose-tdd <link Figma>`. Copilot dừng 2 lần: để duyệt test (rồi khoá test) và để duyệt báo cáo cuối.
