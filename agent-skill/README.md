# figma-compose-tdd

An **agent skill** for AI coding agents (Claude Code, OpenAI Codex, Cursor, GitHub Copilot,
Windsurf, Gemini CLI and any tool that reads `SKILL.md` skills). It makes the agent build an
Android Jetpack Compose feature from a Figma design, **test-first**, with two human gates:

```
Figma ─▶ 1 Plan (UX spec, tag contract, acceptance checks)
      ─▶ 2 Contract + stub screens
      ─▶ 3 Compose UI tests, red          ──▶ 🧑 owner reviews ─▶ 🔒 tests locked
      ─▶ 4 Implement until all locked tests are green
      ─▶   Run through Robot Framework (report.html / log.html with video, logcat, screenshots)
      ─▶ 5 Verify UI: pixel diff of app screenshots vs Figma frames
      ─▶ 6 Report (RESULTS.md, PR)        ──▶ 🧑 owner's final review
```

After the lock the agent may not change the tests (`test-lock.py check` fails the build if it does),
so "green" means the app meets the spec the human approved, not tests bent to fit the code.

## Install

```bash
cd <your Android project>
npx figma-compose-tdd install            # Claude Code (.claude/skills) + .agents/skills, plus detected agents
```

| Command | Installs into |
|---|---|
| `npx figma-compose-tdd install -a claude` | `.claude/skills/figma-compose-tdd` |
| `npx figma-compose-tdd install -a agents` | `.agents/skills/…` (open Agent Skills folder: Codex, Cursor, Copilot, Gemini CLI, OpenCode, Amp…) |
| `npx figma-compose-tdd install -a codex,cursor,copilot,windsurf,gemini` | each tool's own folder |
| `npx figma-compose-tdd install -a all` | every folder above |
| `npx figma-compose-tdd install -g -a claude` | your user folder (`~/.claude/skills`), for all projects |
| `npx figma-compose-tdd install -d <skills folder>` | any other tool: give its skills folder |
| `npx figma-compose-tdd list` | where it is installed and which version |
| `npx figma-compose-tdd install --force` | update to this version |
| `npx figma-compose-tdd uninstall -a all` | remove (only folders that contain this skill) |

Commit the installed folder if the whole team should get the skill.

Then, once per machine:

```bash
pip install -r .claude/skills/figma-compose-tdd/engine/requirements.txt Pillow
python .claude/skills/figma-compose-tdd/scripts/doctor.py
```

Connect the **Figma MCP server** to your agent so it can read the design (without it, give the
agent PNG exports of the frames and the token list).

## Use

Ask your agent, for example:

> Implement this Figma design test-first: https://www.figma.com/design/…  Module `app`, package `com.acme.shop`.

In Claude Code you can also type `/figma-compose-tdd <figma URL>`. The agent stops twice: to let
you review and approve the tests (it then locks them), and for the final review of the report.

## What is inside

```
figma-compose-tdd/
├── SKILL.md                     the workflow the agent follows (6 phases, 2 gates, rules)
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

1. Trong thư mục dự án Android: `npx figma-compose-tdd install` (hoặc `-a <tên tool>` / `-d <thư mục skills của tool công ty>`).
2. Cài Python package: `pip install -r <thư mục skill>/engine/requirements.txt Pillow`, chạy `scripts/doctor.py`.
3. Kết nối Figma MCP cho AI agent.
4. Nhờ agent: "Implement this Figma design test-first: <link Figma>". Agent dừng 2 lần: để anh duyệt test (rồi khoá test) và để duyệt báo cáo cuối.
