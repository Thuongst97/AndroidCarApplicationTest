---
name: figma-compose-tdd
description: Build an Android Jetpack Compose screen, feature or app test-first from a Figma design. Reads Figma, writes a UX spec and plan, writes Compose UI tests, stops for the owner to approve and lock them, implements until green, runs the tests through Robot Framework, diffs the UI against Figma and writes a report. Use when asked to implement a Figma design in Compose, or to plan, test, build or verify a Compose UI from Figma.
argument-hint: <Figma URL> [module, package]
license: MIT
---

# Figma → Compose, test-first

Turn a Figma design into a working Compose feature. Tests are written first and fail; a human
reviews and **locks** them; then the app is implemented until every locked test passes in the
Robot Framework engine and the screens match Figma. **Done = all locked tests green + UI diff under
the threshold + the owner's final review.**

<!-- figma-compose-tdd v1.0.0 -->

Run every command from the repository root. `SKILL_DIR` below is this skill's folder:
`.github/skills/figma-compose-tdd` when installed in the repository (the default), or
`~/.copilot/skills/figma-compose-tdd` for a personal install. Read the reference files when a phase
points to them; they are short. Ask before running commands only where your tool's settings require it.

| Phase | Output | Stop for the human? |
|---|---|---|
| 0 Setup | `doctor.py` OK, scaffolding | no |
| 1 Plan | `<doc>/UX_SPEC.md` (+ Figma PNGs) | only if §8 has open questions |
| 2 Contract + stubs | `TestTags.kt`, screen signatures, stub bodies | no |
| 3 Tests (red) | tests + robots, `<doc>/TEST_PLAN.md`, red run | **yes: review and lock** |
| 4 Implement (green) | app code, lock check OK, Robot report | no |
| 5 Verify UI | `ui-diff/report.md` + diff images | no |
| 6 Report | `<doc>/RESULTS.md`, PR | **yes: final review** |

## Phase 0: Setup

1. `python $SKILL_DIR/scripts/doctor.py`. Fix failures (`pip install -r $SKILL_DIR/engine/requirements.txt Pillow`, adb, a device).
2. Ask, or read from the project: Gradle module, Kotlin package, applicationId, the Figma URL,
   target device size, minimum touch target (48 dp phone, 64 dp automotive), where docs go.
3. `python $SKILL_DIR/scripts/scaffold.py --module <module> --package <pkg> --app <App> --app-id <appId> --min-touch <dp> --screen <Screen> [--screen …] --doc <doc>`
   It never overwrites existing files. Add the Gradle test dependencies it prints if missing.
   If the project already has a `testing/` package with the same classes, keep theirs.

## Phase 1: Plan (no code)

Read [figma.md](./references/figma.md) first: Figma calls may be rationed, so batch them.
1. Read the Figma page: frames, layer names, variables (tokens), prototype links, annotations.
2. Fill `<doc>/UX_SPEC.md`: tokens, navigation, screens and their states, gestures,
   **§6 test-tag contract** (one tag per interactive element, named like the Figma layer) and
   **§7 numbered acceptance checks** (Given/When/Then, literal expected texts from Figma).
3. Export each frame you will compare to `<doc>/figma/<nn-name>.png` at the device's dp size.
4. If §8 (open questions) is not empty, ask the owner and wait. Otherwise continue.

## Phase 2: Contract and stubs

1. `ui/TestTags.kt` = §6 exactly (constants, `fun item(id) = "item_$id"` for lists).
2. Theme from the tokens; sample data (a catalog/fixture object) the tests can reuse.
3. Screen composables with their **final signatures** (state in, callbacks out) and stub bodies
   that render only the root tag. Every test must compile against these.

## Phase 3: Tests first (red)

Read [test-standard.md](./references/test-standard.md).
1. Finish `<App>TestSupport.kt`: theme wrapper, `TestData` from the real sample data.
2. One robot per screen (`robots/`): verbs and checks. Tests use only robot calls.
3. Map every §7 check to ≥ 1 test, plus one contract class per screen in `ScreenContractTests.kt`.
4. Build and run once in a batch (see [devices.md](./references/devices.md)). Every
   behaviour test must fail with an `AssertionError`, never a compile error or crash. Explain the
   tests that pass on stubs.
5. Write `<doc>/TEST_PLAN.md` (class → test → §7 check, red-run numbers), commit and push.
6. **Stop.** Send the owner the test plan and ask them to review. Apply requested changes and re-run red.

## Gate: human review and lock

- Only after the owner approves in words: `python $SKILL_DIR/scripts/test-lock.py lock --module <module> --approved-by "<owner name>"`, commit `tests.lock.json`.
- From now on **do not edit** anything under `<module>/src/androidTest/` or `TestTags.kt`.
  If a test looks wrong, stop and ask; the owner changes it and approves a re-lock.
- Never lock on your own approval or another agent's.

## Phase 4: Implement (green)

1. Replace stub bodies screen by screen, using Figma (`get_design_context` only when needed) and
   the theme tokens. Keep signatures and tags.
2. Fast loop: run one test class; re-run only the failures.
3. `python $SKILL_DIR/scripts/test-lock.py check --module <module>` must print OK.
4. Reported run: `NAME="<App>" $SKILL_DIR/scripts/run-robot.sh robot-tests-<module>` (Windows:
   `run-robot.ps1`) → `results/report.html`, `results/log.html` with video, logcat, screenshots and a
   `flaky` tag for tests that passed on retry. Re-run emulator hiccups with `--rerunfailed` and merge
   with `rebot --merge`.

## Phase 5: Verify UI against Figma

1. Capture the same screens in the same state as the Figma frames: run with
   `-e evidenceScreenshots true`, then
   `python $SKILL_DIR/scripts/pull-evidence.py --app-id <appId> --out shots --rename <Class>_<test>=<nn-name>`.
   A whole-app test (with navigation chrome) matches a whole Figma frame best.
2. `python $SKILL_DIR/scripts/ui-diff.py --actual shots --reference <doc>/figma --out ui-diff --threshold 8`
3. Fix layout differences above the threshold (spacing, sizes, colours), re-run the affected
   tests and the diff. Remaining differences must be explained (fonts, real vs placeholder data).

## Phase 6: Report and hand-off

Fill `<doc>/RESULTS.md`: pass counts per run, lock check output, flaky tests, UI diff table, what
was fixed, deviations. Open a PR with the test plan, the Robot report (zip `results/`), the lock
check output and `ui-diff/`. The owner does the final review; the feature is done when they approve.

## Rules

- Tests are the spec after the lock. Never weaken, skip, `@Ignore` or delete a locked test to get green.
- Expected values in tests come from Figma/UX spec, not from the app code.
- Do not put secrets, internal hostnames or customer data in specs, tests or reports.
- Keep the owner informed at the two gates; between them, keep working.
