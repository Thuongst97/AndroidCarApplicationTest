# The Figma → Compose agent: how it works and how you supervise it

This guide explains the AI agent that turns a Figma design into a tested Compose app, using the
Manual app as the worked example. It is written for developers and test leads who will **run** the
agent and **check its work**.

The agent is a Claude Code skill: [`.claude/skills/figma-to-compose/SKILL.md`](../../.claude/skills/figma-to-compose/SKILL.md).

## 1. The idea in one picture

```mermaid
flowchart LR
    F["Figma design<br/>screens · components · prototype"] --> P["1 · Plan<br/>UX spec + test-tag contract"]
    P --> S["2 · Contract & stubs<br/>TestTags.kt, screen signatures"]
    S --> T["3 · Tests first<br/>robots + tests, all RED"]
    T --> G{{"Human gate<br/>review & LOCK tests"}}
    G --> I["4 · Implement<br/>until all GREEN"]
    I --> R["5 · Verify<br/>Robot report + UI diff vs Figma"]
    R --> H{{"Human gate<br/>final review"}}
```

The agent writes the tests **before** the app, and you lock them before it writes the app. This
turns "the AI says it is done" into "103 tests you approved pass, the screens match Figma within a
limit, and you watched the videos".

**Done means:** all locked tests pass · UI diff below the threshold · the owner approves.

## 2. The phases, with what the agent produced for Manual

| Phase | What the agent does | Output in this repo |
|---|---|---|
| 1 · Plan | Reads the Figma page (screens, components, variables, prototype links). Writes a UX spec with tokens, navigation, every screen's states, a gesture table, a **test-tag contract** (§6) and numbered **acceptance checks** (§7). | [`doc/manual-app/UX_SPEC.md`](../manual-app/UX_SPEC.md) |
| 2 · Contract & stubs | Creates the module, theme from Figma tokens, sample data, `TestTags.kt` (= spec §6) and every screen with its **final signature** but an empty body. | [`TestTags.kt`](../../manual/src/main/java/com/aurelia/manual/ui/TestTags.kt), stub screens (git history) |
| 3 · Tests first | One robot per screen, behaviour tests mapped to every acceptance check, one contract class per screen. Builds and runs them: every behaviour test must fail **on an assertion** (not a compile error or crash). | [`TEST_PLAN.md`](../manual-app/TEST_PLAN.md): 103 tests, 70 red, 33 explained |
| Gate | **You** review the test list, ask for changes, approve. The agent locks the files. | [`manual/tests.lock.json`](../../manual/tests.lock.json) |
| 4 · Implement | Replaces the stubs screen by screen using Figma details. Loops on failing classes only. Never touches locked files. | [`manual/src/main/`](../../manual/src/main) |
| 5 · Verify | Lock check, full run through the Robot engine, screenshots vs Figma frames. | [`RESULTS.md`](../manual-app/RESULTS.md): 103/103, Home diff 7.29 % |
| Gate | **You** review the report, videos and diff. | PR |

## 3. Running the agent

In Claude Code, inside this repository:

```text
Run the figma-to-compose skill on https://www.figma.com/design/<file>.
Module: :myfeature. Target screen 800x480. Stop at the test-lock gate.
```

The agent needs:

- The **Figma connector** (it reads the file through the Figma MCP server). On a Figma Starter plan
  the API budget is small, so the agent batches reads and records what it learned in the spec.
- An emulator or device. In a cloud container without KVM, see the emulator notes at the end of the
  skill file.
- The test framework in `testing/` (copied into the module) and the Robot engine in `robot-engine/`.

You will be asked to act twice: at the **test-lock gate** and at the **final review**.

## 4. Why tests first, and why lock them

An agent that writes both the code and the tests *after* the code tends to write tests that pass
whatever the code does. Three rules prevent that:

1. **Red first.** A test that already passes on an empty screen proves nothing. The agent must show
   that each behaviour test fails, and explain any that do not (for example "no Try it button" is
   true on an empty screen).
2. **Red at an assertion.** The stubs have the final signatures, so the tests compile. The failure
   must be "node not found" or "wrong text", which proves the test looks at the right thing.
3. **Lock.** After your approval:

   ```bash
   python scripts/test-lock.py lock --module manual --approved-by "<your name>"
   python scripts/test-lock.py check --module manual   # OK: 22 locked files unchanged.
   ```

   The lock is a SHA-256 of every file in `src/androidTest/` plus `TestTags.kt`, committed with the
   tests. `check` fails if a single byte changed, a file was added or one was removed. The agent runs
   it before every green claim; put it in CI too. If a test is wrong, the agent must stop and ask;
   only a human re-locks.

## 5. Supervising quality: UI and UX

No single check covers "quality". The agent's output is checked in layers, each catching what the
others miss.

| Layer | Question it answers | How | Who checks |
|---|---|---|---|
| Acceptance checks → behaviour tests | Does the UX work as designed? (swipe opens the roof, filters filter, Undo undoes, back goes back) | 47 tests, each mapped to a numbered check in UX_SPEC §7 | Tests, after **you** approved the mapping |
| Contract tests | Does every screen meet the platform standards? (dark/light, 1.3× font, labels for TalkBack, ≥ 64 dp targets, rotary reachable, required tags present) | 7 tests per screen from one base class | Tests |
| Test lock | Were the approved tests changed to make them pass? | `test-lock.py check` | Script, CI |
| Robot report | What did it actually look like while running? | `log.html`: video, screenshot and logcat per test; `flaky` tag for pass-on-retry | **You** watch a sample of videos |
| UI diff vs Figma | Does it look like the design? | `scripts/ui-diff.py`: % of pixels that differ, limit 8 %; red overlay image | Script + **you** look at the overlay |
| Final review | Does it feel right? (motion, wording, comfort while driving) | Use the app; checklist below | **You** |

### What tests cannot see

Compose tests read the semantics tree, not pixels. They cannot tell that a colour is wrong, text is
clipped, spacing is off or an animation feels slow. That is why the last two layers exist. In the
Manual run, all 103 tests passed on the first implementation, yet the UI diff for Home was **16 %**:
the featured card and tiles were shorter than in Figma. Fixing spacing brought it to **7.29 %**.
Tests proved the behaviour; the diff caught the look.

### Reading the UI diff

```bash
python scripts/ui-diff.py --actual shots/ --reference doc/manual-app/figma/ --out ui-diff/ --threshold 8
```

- `ui-diff/report.md`: one row per screen with the score and PASS/FAIL.
- `ui-diff/<screen>-diff.png`: the Figma frame dimmed, differing pixels in red. Red **blocks** mean
  layout problems (sizes, spacing, missing elements). Red **outlines around text** usually mean a
  different font or real data instead of Figma placeholders. Look before you trust the number.
- Use the tests' evidence screenshots as `shots/` (run with `-e evidenceScreenshots true`); a
  whole-app test such as `NavigationTest` gives the screen with the rail, like the Figma frame.

### Final review checklist

- [ ] `test-lock.py check` prints OK and the PR does not touch `src/androidTest/` or `TestTags.kt`.
- [ ] All tests pass; any `flaky` test has a known cause (the Manual run had emulator ANRs only).
- [ ] Every acceptance check in the spec has at least one test (`TEST_PLAN.md`).
- [ ] UI diff under the limit for each exported frame; overlays look like text-only differences.
- [ ] Watch at least one video per screen in `log.html`: gestures look natural, nothing flashes.
- [ ] Open the app: night and day theme, largest font, a rotary/D-pad pass through each screen.
- [ ] Wording, units and car-safety rules (no long text while driving, glanceable values).

## 6. Limits and good practice

- The agent follows the spec. If the spec is wrong, the tests are wrong: review the acceptance
  checks as carefully as the tests.
- Keep the gate. Approving tests you have not read removes the main protection.
- Export the Figma frames once and commit them (`doc/<app>/figma/`) so the diff does not depend on
  API calls.
- A slow emulator causes ANRs and timeouts that look like failures. Check the error before blaming
  the app, re-run with `--rerunfailed`, and merge with `rebot --merge`.
