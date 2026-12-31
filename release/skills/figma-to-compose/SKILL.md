---
name: figma-to-compose
description: Build or check an Android Jetpack Compose screen from a Figma design, end to end. Reads the Figma frame, generates and writes the Compose tests, implements the UI, runs the tests, compares the result with Figma and gives a report. Use when the user gives a Figma link and wants the screen built, tested or checked, or asks to run UI Match.
argument-hint: "[Figma link] [how the screen should behave]"
---

# UI Match full workflow: Figma → tests → implementation → test run → report

Do the whole flow yourself with the `ui-match` command. It reads Figma, generates the tags and the
capture tests, runs them on this computer with Robolectric and scores the result. A device is needed only in step 7. You write the behaviour tests and the UI
code. It is the only source of design data and scores: do not read the frame another way, and do not
judge by eye whether a screen matches.

Run commands from the root of the app's repository, with the environment variable `UI_MATCH_LANG=en` so that
every message is in English. Add `--json` and read stdout; progress and hints go
to stderr. If `ui-match` is not found, use `ui-match\ui-match.bat` (Windows) or `sh ui-match/ui-match.sh` in the
repository, then `python -m ui_match`. If nothing works, stop and ask the person to run the setup in the `ui-match` folder.

**You stop for the person once, in step 4.** Everything else runs without asking.

## 1. Check the machine

`ui-match doctor --json`. Repair what you can. The person has to do this: save the
Figma token with `ui-match token` in their own terminal. Never ask for the token in chat, print it or
write it to a file. `repo: false` is normal before step 2, and a missing
device is fine until step 7.

### New, already built, or updated?

The person often sends a link without saying which. Find out yourself before you create or change anything:

| What you find | Do |
|---|---|
| No `ui-match/screens.yaml` | Go on with step 2. The app can still have these screens: see the last row. |
| `screens.yaml` has screens | Run `ui-match updates "<link>" --json` first and follow the skill `figma-sync-design`. `same`: the design did not change, so do not touch the UI code. `changed` or `picture`: only those parts. Frames in `new` that are new screens: step 2, only for them. |
| Another Figma file than `figma_file` in `screens.yaml` | Stop and ask the person: one repository uses one Figma file. |
| The app has the screen, but `screens.yaml` does not | Step 2 with the existing composable (search the code for its texts and its name), never a second screen. Then add only missing tags, run, and report. Change its UI only after the person agrees. |

Tell the person in one line which case it is, for example "4 screens are built and unchanged, 1 changed, 2 are new".

## 2. Test cases from Figma

**One link of a whole design, a page or a large frame** is the normal case. You decide which frames are screens and take them, without
asking: the person reviews the result. Follow [references/find-screens.md](references/find-screens.md) (`ui-match pick "<link>" --json`), then
go on with the steps below. Do not ask for more links, a list or a choice first.

**The person named the screens already.** Several links (`ui-match cases "<link 1>" "<link 2>" --json`) take exactly one screen
each, and `ui-match cases <file>.uimatch.json --json` takes the screens that the person exported with the UI Match plugin in Figma,
without a token.

`ui-match cases "<link>" --json` is for a small file or the link of one frame. The link of a frame takes that frame, a link
without `node-id` or `--all` takes every screen of the file, and `--frame <node-id>` picks more than one. Designers often
draw many screens with notes on one large frame (`2.1`, `2.2`): then each screen inside becomes its own test case and the notes
are left out. The link of the large frame takes only its screens. Run `ui-match frames "<link>"` first and compare the list with
the design. When it is wrong, add the size of a screen, for example `--size 1920x720`. When one item holds a title, a version table
and the screens, and no frame is just a screen, ask the person to drag a box around each screen on the page Designs of the web app.
Never test the whole item as one screen. Such a screen has a `figma_node` like `12:34@200,900,960,360=1920x720`. For each frame it

- declares the screen in `ui-match/screens.yaml`, which it creates when there is none;
- saves the reference picture and the spec, and writes the test case `ui-match/cases/<id>.md`;
- generates the tags and the capture test, and adds an empty composable when the app has none.

Then:

1. Do everything in `todo`.
2. Check each new `composable` in `screens.yaml`. When the app already has the screen under another name, put that
   name there, delete the empty composable it added and run `ui-match gen --json`.
3. Fill in `theme`, and `fixture` or `render` for a composable with parameters:
   [references/screens-yaml.md](references/screens-yaml.md). Frames named `Climate / Default` and `Climate / Off` become two states of
   one screen, so they need different fixtures. Run `ui-match gen --json` again.

When the user only wants test cases, use the skill `figma-test-cases` instead: it ends after the review.


One frame is one state of a screen (default, off, error). Figma calls are limited on some plans, so read the design once
and work from `ui-match/specs/<id>.json` and the PNG next to it. `ui-match sync` reads it again after the designer
changed something; run `ui-match gen` after it. For a new version of the design, use the skill `figma-sync-design`: it says what each screen needs.

## 3. Write the behaviour cases

The tool wrote the cases for how a screen looks. You write the cases for what it does (taps, toggles, disabled and
error states) in `ui-match/behaviour/<id>.yaml`: [references/behaviour-tests.md](references/behaviour-tests.md). Mark
every case you guessed as `assumed`. Write no test code yet: the person may change the cases.

Skip this step for a screen the app already has, when the user only wants it checked.

## 4. Stop once for the person

First export the icons and pictures, so that the person sees them too: `ui-match assets --json` (skill `figma-export-assets`). Then

`ui-match review --json`

It starts the web app when it is not running, opens the page in the browser and waits until the person decided on every screen, at most 9
minutes. Before you run it, tell the person in one message: the address (`http://127.0.0.1:8000`, or what the command prints; from another computer one of
`other_urls`), how many screens and behaviour cases there are, and which cases you assumed, one line each. When your terminal
stops commands earlier than that, use `--wait 1` and repeat.

The person compares each screen with its picture and its icons, presses **Approve**, or writes what is wrong and presses **Reject**, or removes a
screen that you took too many. The page updates by itself when you change something. The answer:

| Field | Do |
|---|---|
| `edit` | Change what `notes` say (the key is the case, an empty key is about the whole screen), then run `ui-match review --json` again. |
| `ready` | Approved. Go on with these at once, without asking again: the tests, step 5, step 6. |
| `removed` | The person does not want this screen. Do not take it again. |
| `waiting` | Not decided yet. Run the command again. After three times without a decision, end with the address, and say that you go on when they write to you. |

A screen can say `confirm_mapping` after its first run: there the person checks the pairs on the **Match elements** page, which only Verify needs. Do not wait for it.
Never approve the cases or confirm the mapping yourself, and do not build a screen that is still in `waiting`. When no screen waits, the command
ends at once: go on.

After the review, write one test for each approved case and put its name in `test`:
[references/behaviour-tests.md](references/behaviour-tests.md). Give the empty composable its final signature and keep
its body empty, so that the tests compile and fail.

## 5. Implement

Act on `state` and `next_step` of `ui-match status --json`:

| state | Do |
|---|---|
| `NEW` | Run `ui-match run --screen <id> --json` once on the empty composable: it must give **FAIL** with `presence` findings, and `violations` must list your behaviour tests, each failed on an assertion. ERROR or PASS is wrong: fix that first. Then implement from the spec and the PNG. |
| `PARTIAL` | For each of the `missing_tags`, look for the component first. If the screen already has it, only add the tag. Write it only when it is not there. |
| `CHANGED` | `ui-match changes --screen <id> --json` lists what the designer changed. Edit only those parts. |
| `IMPLEMENTED` | Do not touch UI code. Run, then report. Fix findings only after the person agrees. |

| next_step | Do |
|---|---|
| `edit_cases` | The notes of the person (`cases.notes`), step 4. |
| `implement` | The table above. |
| `run` | Step 6. |
| `confirm_mapping` | Go on with your work. Tell the person at the end, before step 7. |
| `review` | Give the person `report_url`. Continue with other screens. |
| `done` | Nothing. |

Code rules:

- Icons and pictures come from Figma: `ui-match assets --screen <id> --json`, see the skill `figma-export-assets`. Never redraw them.
- Use the generated constants (`ClimateTags.BTN_TEMP_UP`), never the string.
- Use the components, theme and dimensions the project already has. If a value from the spec is not in
  the theme, say so instead of adding a one-off colour.
- No absolute offsets only to make the numbers match.

## 6. Run and fix

`ui-match run --screen <id> --json`. It draws the screen on this computer with Robolectric, without a device or an APK, compares it with
Figma, and runs the behaviour tests that `ui-match/behaviour/<id>.yaml` names. A behaviour test that did not pass is in `violations`,
and makes the run **FAIL** although the picture is right.

In the last round of a screen add `--open`: the web app then shows the UI on top of the Figma picture.

If Robolectric cannot draw the screen (native code of the car, a map, a video), add `--on-device`. That builds the APK and uses the device chosen
on the **Device** page; `--device <serial>` or `--all-devices` overrides it. Behaviour tests do not run there, only in Robolectric and in step 7.

| Exit code | Meaning | Do |
|---|---|---|
| 0 | PASS | Next screen. |
| 1 | FAIL: the UI differs, or a behaviour test did not pass | Fix the code, highest severity first. Run again with `--fix-round <1..3>`. |
| 2 | ERROR: could not compare | Not a fix round. Repair the build or the settings. |

`causes` in the JSON puts findings together that most likely have one cause: fix the cause, not each finding.
`together`: the same offset, look at their shared container or spacing. `font`: another font than in Figma. `numbers`: maybe
sample data, tell the person. `tag`: the element is on the screen without its `testTag`, add the tag.

At most **3 fix rounds** per screen. Stop early when a round does not reduce the number of findings, or
when another screen gets worse. Then keep the report and list what is left.

## 7. Verify and hand over

When every screen in scope passes, do the last check. `ui-match doctor --json` shows whether a device or an emulator is connected.
With one: `ui-match verify --json --out ui-match-report`. Without one add `--robolectric`, and say in your last message that the device itself was not checked. It builds clean, runs
everything again, checks that nothing generated or confirmed was changed, and runs the tests of the
repository. Every approved case needs a `test` that passes. Do not commit `ui-match-report`.

End with one message: the result of each screen with its score, the behaviour tests that pass, what is
left, your assumptions, and the path of `ui-match-report/report.html`. The person looks at the report and
presses **Verify** in the web app. Only a person sets VERIFIED.

## Never

- Edit the generated test file, tag file, `ui-match/cases/`, `ui-match/specs/`, `ui-match.lock.json` or `approvals.json`.
- Loosen a threshold, add a mask, or mark something as ignored.
- Set a finding to Accepted or False positive.
- Change an approved behaviour case to fit the code. If it is wrong, change it, say so and ask for a new review.
- Weaken, delete or disable a test to get a pass.
- Open or change the UI Match database, or call its web endpoints, to do any of the above.

`ui-match verify` compares hashes and fails when one of these happened. If a finding looks wrong, say
why and let the person decide.
