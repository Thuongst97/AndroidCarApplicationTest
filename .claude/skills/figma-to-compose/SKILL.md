---
name: figma-to-compose
description: Build an Android Compose feature test-first from a Figma design. Use when asked to implement a Figma screen or app, to "run the agent" on a design, or to check an implemented screen against Figma with UI Match.
---

# Figma → Compose, test-first

Turns a Figma design into a working Compose feature in this repo. Tests are written first and
fail; a human reviews and locks them; then the app is implemented until every test passes in the
Robot Framework engine and the screens match Figma. **Done = all tests green + `ui-match verify` PASS
+ the owner's final review.**

Worked example: the Manual app (`manual/`, spec `doc/manual-app/UX_SPEC.md`).

## UI Match is the only source of design data and scores
`tools/ui-match` reads Figma, generates tags and capture tests, compares and reports. Read
`tools/ui-match/ui_match/skill/SKILL.md` and follow its loop (`sync`, `gen`, `status`, `run`, `verify`). Do not
read frames through the Figma MCP, write tag files by hand, or score with `scripts/ui-diff.py`. The
phases below are for behaviour (taps, navigation, state). A screen that is already implemented only
needs `ui-match run`: a report, no code changes.

## Inputs
- Figma file URL and frame node ids, declared in `ui-match/screens.yaml`. Figma MCP only for what
  UI Match does not read: prototype links and variables. Calls are rationed (Starter plan: ~20/month).
- The test standard: `doc/COMPOSE_TEST_STANDARD.md` and the generic `testing/` package.

## Phase 1: Plan (no code)
1. `ui-match sync` + `ui-match gen`. Read `ui-match/specs/*.json` and the PNGs next to them.
2. Write or update `doc/<app>/UX_SPEC.md`: tokens, navigation graph, each screen's content and
   states, gesture table, **§6 test-tag contract** (one tag per interactive element, the same names
   as the Figma layers) and **§7 numbered acceptance checks**.
3. Post the plan to the owner if anything in Figma is ambiguous. Otherwise continue.

## Phase 2: Contract and stubs
1. Module setup (Gradle, manifest, theme from tokens, sample data).
2. Tags: use the generated `<Screen>Tags.kt`. Only tags that are not in Figma go in `ui/TestTags.kt`.
3. Screen composables with their **final signatures** (state in, callbacks out) and stub bodies that
   render only the root tag. Every test must compile against these.

## Phase 3: Tests first (red)
1. Copy `testing/` into the module's androidTest; add `<App>TestSupport.kt` (config with 64dp
   touch target, theme wrapper, `Calls` recorder, `TestData` from the real catalog) and a
   `<App>ScreenContract` base that also asserts the screen's required tags.
2. One robot per screen (`robots/`): verbs (`tapX`, `swipeX`) and checks (`assertX`). Tests use
   only robot calls, Given/When/Then layout, names `subject_condition_expectedResult`.
3. Map every §7 acceptance check to at least one test, plus one contract class per screen.
   Gestures: `performTouchInput { swipeLeft() / longClick() / click(percentOffset(..)) }`.
   Timers/snackbars: `mainClock.autoAdvance = false` + `advanceTimeBy`.
4. Build, install, run **once in a batch** (`am instrument -w -r <pkg>.test/androidx.test.runner.AndroidJUnitRunner`).
   Every behaviour test must fail with an `AssertionError` (missing node or wrong value), never a
   compile error or crash. Tests that pass on stubs must be explained (e.g. "no Try it" checks).
5. Push, then send the owner the test list (class → test names → acceptance check) and **stop**.

## Gate: human review and lock
- The owner reads the tests, asks for changes, then approves.
- Lock: `python scripts/test-lock.py lock --module <module> --approved-by "<owner>"`, commit
  `tests.lock.json`.
- From here on the agent **must not edit** anything under `src/androidTest/` or `TestTags.kt`.
  If a test looks wrong, stop and ask; the owner changes it and re-locks.

## Phase 4: Implement (green)
1. Replace stub bodies screen by screen, using the spec of `ui-match` for layout and the
   theme tokens for colours/type. Keep signatures.
2. Fast loop: run one class with `am instrument -e class <pkg>.<Class>`; re-run only failures.
3. Before calling it green: `python scripts/test-lock.py check --module <module>` must print OK.
4. Full run through the Robot engine: `SUITES=robot-tests-<app> NAME=<App> scripts/run-robot.sh` →
   `results/log.html`, `report.html` (videos, screenshots, flaky tags).

## Phase 5: Verify UI against Figma
Follow the fix loop in `tools/ui-match/ui_match/skill/SKILL.md`: at most 3 rounds per screen, then
`ui-match verify`. The person confirms the mapping, reviews findings and presses Verify in the web app.

## Phase 6: Hand-off
PR with: test list, Robot report, lock check output, UI Match report. The owner does the final
review; the feature is done when they approve.

## Emulator notes (cloud container)
No KVM: `ANDROID_I_WANT_MY_TCG=yes emulator -avd atd -no-window -accel off`, image
`system-images;android-30;aosp_atd;x86_64`. Set the real screen in the AVD's `config.ini`
(`hw.lcd.width=800`, `hw.lcd.height=480`, `hw.lcd.density=160`): `wm size` cannot go past twice the
physical width. Animations off. Expect ~5 s per test in one batch, ~30 s per test through the Robot
engine (one instrumentation per test, with video). Under software CPU an occasional ANR
(`keyDispatchingTimedOut`) is the emulator, not the app: re-run with `--rerunfailed` and merge with `rebot --merge`.
