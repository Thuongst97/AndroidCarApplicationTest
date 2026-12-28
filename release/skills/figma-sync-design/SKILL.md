---
name: figma-sync-design
description: Find out what changed in a Figma design since the screens of an Android app were built, and bring tests and Compose UI up to date. Says for each screen whether a new test, a changed test or a changed implementation is needed. Use when the designer updated Figma, a new design version arrived, or the user asks to sync, update or re-check a design.
argument-hint: "[Figma link of the new version, if it has another link]"
---

# UI Match: sync a changed design

The tool compares Figma with the specs in the repository. You do the work it lists, and nothing else: code of a screen that did not
change is not touched.

Run commands from the root of the app's repository, with `UI_MATCH_LANG=en`. If `ui-match` is not found, use `ui-match\ui-match.bat`
(Windows) or `sh ui-match/ui-match.sh`. The repository needs `ui-match/screens.yaml`: without it, use the skill `figma-to-compose`.

## 1. Look

`ui-match updates --json`. Add the link when the design moved to another page: `ui-match updates "<link>" --json`.

It first asks Figma for the version of the file. When that is the same as last time, nothing changed and it stops there. This costs none of the
monthly calls of a view-only account. With `quick_check: false` the token has no `file_metadata:read`, so each look reads the whole design:
tell the person once, and do not run it again without a reason.

Do not judge by node ids. Figma gives a screen a new id when a designer copies or redraws it, even when nothing changed, and an edited
screen can keep its id. The tool compares the content.

## 2. Decide per screen

| `status` | Meaning | `do` |
|---|---|---|
| `same` | Nothing changed | Nothing |
| `moved` | New node id, same content | Only step 3. No code |
| `changed` | `changes` lists elements that were added, removed or have other values | `update_implementation`, and `update_tests` when an element or a text changed |
| `picture` | Same elements, but a colour, icon or picture is different | `update_implementation`. Compare the old and the new PNG, and export the icons again |
| `gone` | The frame was deleted | `ask_person`. `maybe` lists frames that look alike |

`new` lists frames that nobody looked at yet (`write_tests`, `implement`):

- with `like: <screen>`: probably a newer version of that screen, next to the old one. When the title or the version table says so, take it as the new
  design of the same screen: `ui-match updates --apply <screen>=<node_id>`. Otherwise it is another state;
- without `like`: a new screen, or only a note or a table. Decide as in the skill `figma-to-compose`, "Find the screens", and take screens with
  `ui-match pick "<link>" "Seat / Heating=12:34" --json`.

Never delete a screen, its tests or its code because its frame is gone. Ask.

## 3. Take the new design

`ui-match updates --apply <screen> <screen> --json` for every screen with the status `moved`, `changed` or `picture`, all in one command.

It writes the new specs, PNGs and generated tests, and keeps the tags of elements that have a new id. The answer has:

- `review_again`: screens that got another frame with another look. The person has to approve them on the **Test case** page first;
- `still_waiting` and `new`: what is left.

When you looked at every frame in `new` and took what is needed, run `ui-match updates --seen --json`, so that notes and tables are not listed again.

## 4. Update the code

`ui-match status --json` gives the `next_step` of each screen. Work screen by screen, tests first:

- **`write_tests`**: a new screen. Go on with the skill `figma-to-compose`, "Write the behaviour cases".
- **`update_tests`**: the capture test is generated, never edit it. Change only the behaviour tests and `ui-match/behaviour/<id>.yaml`:
  a test that uses a removed element or an old text, and a case for each added element that can be used. Mark guesses as `assumed`.
  Run them: they must fail for the right reason before you change the UI.
- **`update_implementation`**: edit only what `changes` names. An added element gets the generated tag. A removed element goes away with its
  state and strings, if nothing else uses them. Values that come from the theme are changed in the theme only when every screen with
  that value changed, too: otherwise say so and ask.

Then `ui-match run --screen <id> --build --json` for the changed screens, and fix findings as in `figma-to-compose`, "Run and fix". Never change thresholds, masks, findings
or generated files.

## 5. Report

One table: screen, what changed in the design, tests (new, changed, none), UI (changed, none), result of the run. Below it: screens that are gone,
frames you left out, and what the person has to approve. For screens without a change, give only the number.
