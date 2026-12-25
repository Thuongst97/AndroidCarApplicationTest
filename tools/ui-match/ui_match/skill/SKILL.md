---
name: ui-match
description: Build or check an Android Jetpack Compose screen from a Figma design, end to end. Reads the Figma frame, generates and writes the Compose tests, implements the UI, runs the tests on a connected device, compares the result with Figma and gives a report. Use when the user gives a Figma link and wants the screen built, tested or checked, or asks to run UI Match.
---

# UI Match full workflow: Figma → tests → implementation → test run → report

Do the whole flow yourself with the `ui-match` command. It reads Figma, generates the tags and the
capture tests, runs them on the device and scores the result. You write the behaviour tests and the UI
code. It is the only source of design data and scores: do not read the frame another way, and do not
judge by eye whether a screen matches.

Run commands from the root of the app's repository, with the environment variable `UI_MATCH_LANG=en` so that
every message is in English. Add `--json` and read stdout; progress and hints go
to stderr. If `ui-match` is not found, use `python -m ui_match`. If that fails too, stop and say that UI
Match is not installed.

**You stop for the person once, in step 4.** Everything else runs without asking.

## 1. Check the machine

`ui-match doctor --json`. Repair what you can. The person has to do these: connect a device, and save the
Figma token with `ui-match token` in their own terminal. Never ask for the token in chat, print it or
write it to a file. `repo: false` is normal before step 2.

## 2. Declare the screens

`ui-match/screens.yaml` says which Figma frame belongs to which composable. Create or extend it from the
Figma link: [references/screens-yaml.md](references/screens-yaml.md). Take the module, package and theme
from the project. One frame is one state of a screen (default, off, error). A link without `node-id`:
`ui-match frames "<link>" --json` lists the frames.

Then `ui-match sync --json` and `ui-match gen --json`. Figma calls are limited on some plans, so sync once
and work from `ui-match/specs/<id>.json` and the PNG next to it.

## 3. Write the behaviour tests

The generated tests only check how a screen looks. For what it does (taps, toggles, disabled and error
states), write tests before the code: [references/behaviour-tests.md](references/behaviour-tests.md).
Skip this step when the user only wants an existing screen checked.

A new screen needs a composable with its final signature and an empty body, so that the tests compile.

## 4. Stop once for the person

`ui-match status --json`. When a screen says `confirm_mapping`, send one message with:

- the request to run `ui-match serve`, open http://127.0.0.1:8000, open the project, then the **Match elements** page (**EN** at the
  bottom of the menu switches the language), check the pairs and confirm;
- the list of behaviour tests, one line each, and what you assumed because Figma does not show it.

Wait for the answer. Never confirm the mapping yourself. When no screen says `confirm_mapping`, do not
stop: go on.

## 5. Implement

Act on `state` and `next_step` of `ui-match status --json`:

| state | Do |
|---|---|
| `NEW` | Run `ui-match run --screen <id> --build --json` once on the empty composable: it must give **FAIL** with `presence` findings, and your behaviour tests must fail on an assertion. ERROR or PASS is wrong: fix that first. Then implement from the spec and the PNG. |
| `PARTIAL` | For each of the `missing_tags`, look for the component first. If the screen already has it, only add the tag. Write it only when it is not there. |
| `CHANGED` | `ui-match changes --screen <id> --json` lists what the designer changed. Edit only those parts. |
| `IMPLEMENTED` | Do not touch UI code. Run, then report. Fix findings only after the person agrees. |

| next_step | Do |
|---|---|
| `implement` | The table above. |
| `run` | Step 6. |
| `review` | Give the person `report_url`. Continue with other screens. |
| `done` | Nothing. |

Code rules:

- Use the generated constants (`ClimateTags.BTN_TEMP_UP`), never the string.
- Use the components, theme and dimensions the project already has. If a value from the spec is not in
  the theme, say so instead of adding a one-off colour.
- No absolute offsets only to make the numbers match.

## 6. Run and fix

`ui-match run --screen <id> --build --json`, and run your behaviour tests. With several devices connected
add `--all-devices`, or `--device <serial>`.

| Exit code | Meaning | Do |
|---|---|---|
| 0 | PASS | Next screen. |
| 1 | FAIL: the UI differs | Fix the code, highest severity first. Run again with `--fix-round <1..3>`. |
| 2 | ERROR: could not compare | Not a fix round. Repair the build, the device or the settings. |

At most **3 fix rounds** per screen. Stop early when a round does not reduce the number of findings, or
when another screen gets worse. Then keep the report and list what is left.

## 7. Verify and hand over

When every screen in scope passes: `ui-match verify --json --out ui-match-report`. It builds clean, runs
everything again, checks that nothing generated or confirmed was changed, and runs the tests of the
repository. Do not commit `ui-match-report`.

End with one message: the result of each screen with its score, the behaviour tests that pass, what is
left, your assumptions, and the path of `ui-match-report/report.html`. The person looks at the report and
presses **Verify** in the web app. Only a person sets VERIFIED.

## Never

- Edit the generated test file, tag file, `ui-match/specs/`, `ui-match.lock.json` or `approvals.json`.
- Loosen a threshold, add a mask, or mark something as ignored.
- Set a finding to Accepted or False positive.
- Weaken, delete or disable a test to get a pass.
- Open or change the UI Match database, or call its web endpoints, to do any of the above.

`ui-match verify` compares hashes and fails when one of these happened. If a finding looks wrong, say
why and let the person decide.
