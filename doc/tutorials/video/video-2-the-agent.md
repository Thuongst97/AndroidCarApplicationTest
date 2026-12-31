# Video 2 script: "From Figma to tested app with an AI agent, and how to supervise it" (≈ 12 min)

**Audience:** developers, test leads and designers. **Language:** English.
**Companion doc:** [02-the-figma-to-compose-agent.md](../02-the-figma-to-compose-agent.md).
**Format:** screen recording (browser with Figma, Claude Code, IDE, emulator, report) + voice-over.
Clips marked 🎞 are in [`clips/`](clips/README.md).

## Scenes

| # | Time | On screen | Narration |
|---|---|---|---|
| 1 | 0:00 | Figma file: 9 Manual screens, then the prototype playing | "This is a Figma design for a car manual app: nine screens, components, design tokens and a clickable prototype. Can an AI agent turn it into a working, tested Android app, and how would we know it did a good job?" |
| 2 | 0:40 | 🎞 `agent-overview.mp4` flow slide, or the diagram from the doc | "The agent follows a test-first flow with two human gates. Plan, contract, tests first, then we review and lock the tests. Only then does it implement, and finally it verifies against Figma." |
| 3 | 1:30 | `SKILL.md` scrolling | "The agent is a Claude Code skill, a written procedure with phases and rules. Anyone on the team can read exactly what it will do." |
| 4 | 2:00 | `UX_SPEC.md`: gesture table, §6 tags, §7 acceptance checks | "Phase one: it reads Figma and writes a UX spec. Two parts matter most: the test-tag contract, which reuses Figma layer names, and eleven numbered acceptance checks, like 'swipe down on the pad opens the sunroof'." |
| 5 | 3:00 | Stub `Screens.kt` (git history) next to `TestTags.kt` | "Phase two: screens with their final signatures and empty bodies. The tests can compile against them, but nothing works yet." |
| 6 | 3:40 | `TEST_PLAN.md` table; then a test file | "Phase three: the tests. 47 behaviour tests, each mapped to an acceptance check, and 56 contract tests. The agent runs them on the emulator: 70 fail, all on assertions, not compile errors. The 33 that pass are explained." |
| 7 | 4:40 | Thread message asking for review; `test-lock.py lock`; `tests.lock.json` | "Gate one. We read the test list and approve. The agent locks the tests: a hash of every test file. From now on, if it changes a single byte, the check fails." |
| 8 | 5:30 | IDE: implemented screens; terminal `test-lock.py check` → OK | "Phase four: implementation, screen by screen. Before claiming green, it proves the tests were not touched." |
| 9 | 6:10 | 🎞 `agent-overview.mp4` (phase 4 slide) or terminal output "103 tests, 0 failed" | "All 103 locked tests pass." |
| 10 | 6:40 | Robot `report.html` → `log.html`, open a test, play its video | "Phase five: the full run through Robot Framework. Every test has a video. Eight tests failed the first time because the emulator froze, an ANR before the test even started. They passed on re-run and the report shows that honestly." |
| 11 | 7:40 | `figma-vs-app.png`, then the red diff overlay | "But tests read the semantics tree, not pixels. All tests were green, yet the Home screen differed from Figma by 16 percent: the cards were too short. The diff overlay shows red blocks where layout differs." |
| 12 | 8:40 | After fix: 7.29 % PASS; overlay with only text outlines | "After fixing spacing it's 7.3 percent, under the 8 percent limit. The remaining red is text: real data instead of Figma placeholders, and a different font." |
| 13 | 9:20 | Doc table "Supervising quality" | "So quality is checked in layers. Behaviour tests check the UX. Contract tests check accessibility and car standards. The lock protects the tests. Videos let you see it run. The diff checks the look. And a person does the final review." |
| 14 | 10:30 | Final review checklist; 🎞 `agent-overview.mp4` (checklist slide), then the app on a device with a rotary pass | "The final review: lock OK, all green, every acceptance check covered, diffs under the limit, a few videos watched, and the app used in both themes, with big fonts and the rotary knob." |
| 15 | 11:20 | Closing slide | "The agent does the heavy lifting; you keep the two decisions that matter: what 'correct' means, and whether it's good enough to ship." |

## Editing notes

- Show the two gates with a distinct colour or a lock icon.
- Put the numbers (103 tests, 70 red, 16 % → 7.29 %) as on-screen captions.
- Blur any personal account names in Figma and the IDE.
