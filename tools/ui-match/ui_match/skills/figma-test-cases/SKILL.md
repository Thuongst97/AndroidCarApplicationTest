---
name: figma-test-cases
description: Create test cases from a Figma design for an Android Compose app, without writing any UI code. Finds the screens and popups in the design, saves their pictures, measures and icons, writes what each screen must look like and do, and opens a page where the person reviews them. Use when the user asks for test cases, test specs or screen pictures from Figma, before or without an implementation.
argument-hint: "[Figma link] [which screens, optional]"
---

# UI Match: test cases from a Figma design

The result is a reviewed list of test cases. You do not write or change the app's UI, and you do not run tests on a device: that is the skill
`figma-to-compose`, which goes on from here.

Run commands from the root of the app's repository, with `UI_MATCH_LANG=en`. If `ui-match` is not found, use `ui-match\ui-match.bat`
(Windows) or `sh ui-match/ui-match.sh`. Read Figma only with `ui-match`, never with a Figma MCP server: a view-only account has about 20
calls a month.

## 1. Check the machine

`ui-match doctor --json`. Only `figma_token` has to be ok. A missing device, and `repo: false`, are fine here. When the token is missing, the person saves
it with `ui-match token` in their own terminal. Never ask for it in chat, print it or write it to a file.

## 2. Find the screens and take them

`ui-match pick "<link>" --json` lists the screens, the popups and the small UI in the design. You decide which of them to take, without asking
first. Follow [find-screens.md](../figma-to-compose/references/find-screens.md), sections 1 to 4: what to leave out (titles, version tables, notes, old
versions), how to name them, and to look at every saved picture yourself afterwards. Take all in one command:

`ui-match pick "<link>" "Seat / Heating=12:34" "Seat / Massage=12:56" "Roof popup=12:99" --json`

When the person gave the link of one popup, button or widget, take only that one. For each one this writes

- `ui-match/specs/<id>.png` and `<id>.json`: the picture and the measures from Figma;
- `ui-match/cases/<id>.md`: the cases for how it looks (position, size, text, colour), one for each element;
- the generated capture test, its tags, and an empty composable when the app has none. Leave those as they are.

Of `todo` in the answer, do what it says about the build file, so that the generated tests compile.

## 3. Export the icons

`ui-match assets --json`. The person then sees them next to each screen.

## 4. Write what each screen does

One file for each screen, `ui-match/behaviour/<id>.yaml`: format and rules in [behaviour-tests.md](../figma-to-compose/references/behaviour-tests.md), section
"The cases". Open the picture and the spec first. Cover

- each element that can be tapped, dragged or typed into;
- each state that has its own frame, and how to get there: on, off, disabled, selected, error, loading;
- limits: the lowest and the highest value, empty and very long texts;
- popups: what opens them, and what each button and a tap outside do.

Figma does not say what a tap does. What you guess has `source: assumed`. Do not invent product rules, and do not write a case for something
that is only decoration. Write no test code yet: the person may change the cases.

## 5. Let the person review

Tell the person in one message: how many screens and cases there are, which ones you assumed, what you left out and why, and which screens you are
unsure of. Then run

`ui-match review --json`

It opens the page **Test case** and waits, at most 9 minutes. When your terminal stops commands earlier, use `--wait 1` and repeat. The answer:

| Field | Do |
|---|---|
| `edit` | Change what `notes` say (the key is the case, an empty key is about the whole screen), then run it again. |
| `ready` | Approved. |
| `removed` | The person does not want this screen. Do not take it again. |
| `waiting` | Not decided yet. Run it again. After three times, end with the address and say that you go on when they write. |

Never approve anything yourself.

## 6. Hand over

One table: screen, cases for the look, cases for the behaviour, approved or not. Then stop, and say how to go on: "Use the figma-to-compose skill
to implement the approved screens". Do not start with that unless the person asks for it.
