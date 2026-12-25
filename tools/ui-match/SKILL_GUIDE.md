# UI Match: the only source of design data, generated tests and scores

`ui-match` reads Figma, generates the tag file and one
capture test per screen, runs them, compares with Figma and writes the report. When the repository has
`ui-match/screens.yaml`, use it **instead of** reading Figma through MCP, writing tags by hand,
or scoring with `scripts/ui-diff.py`. Two sources of numbers would disagree.

## Loop

Run the commands from the repository root. Always read the JSON, not the text. stdout is only JSON;
progress and hints go to stderr.

1. `ui-match sync --json` then `ui-match gen --json`. A Figma link that is not declared yet: add the
   screen to `ui-match/screens.yaml` first (`id`, `figma_node`, `composable`, and `fixture` or `render`).
2. `ui-match status --json`, then act on `next_step` of each screen:

| next_step | Do |
|---|---|
| `confirm_mapping` | **Stop.** Ask the person to confirm on the Mapping page (`ui-match serve`). Never do it yourself. |
| `implement` | See the table below, then run. |
| `run` | `ui-match run --screen <id> --build --json` |
| `review` | Give the person `report_url`. Continue with other screens. |
| `done` | Nothing. |

| state | Implement |
|---|---|
| `NEW` | Create the composable with its final signature and an empty body. Build and `ui-match run` once: it must **FAIL** with `presence` findings. ERROR (it does not build, the test crashes) or PASS is wrong: fix that first. Then implement from `ui-match/specs/<id>.json` and the PNG next to it. |
| `PARTIAL` | For each of the `missing_tags`, look for the component first. If the screen already has it, only add the tag. Write it only when it is not there. |
| `CHANGED` | `ui-match changes --screen <id> --json` lists what the designer changed. Edit only those parts. |
| `IMPLEMENTED` | Do not touch UI code. Run, then report. Fix findings only after the person agrees. |

3. Fix loop, at most **3 rounds** per screen: read the findings, fix the code, then
   `ui-match run --screen <id> --build --fix-round <1..3> --json`. Highest severity first. Stop early
   and show the person the report when a round does not reduce the number of findings, or when another
   screen gets worse. Exit code: 0 PASS, 1 FAIL, 2 ERROR. ERROR is not a fix round: repair the cause.
4. `ui-match verify --json` when every screen in scope passes. It builds clean, runs everything again,
   checks that nothing generated or confirmed was changed, and runs the repository's own tests.
5. Give the person the report link. Only a person sets VERIFIED, in the web app.

## Code rules

- Use the generated constants (`ClimateTags.BTN_TEMP_UP`), never the string.
- Use the components, theme and dimensions the project already has. If a value from the spec is not in
  the theme, say so instead of adding a one-off colour.
- No absolute offsets only to make the numbers match.

## Never

- Edit the generated test file, tag file, `ui-match/specs/`, `ui-match.lock.json` or `approvals.json`.
- Loosen a threshold, add a mask, or mark something as ignored.
- Set a finding to Accepted or False positive.
- Delete or disable an existing test.
- Open or change the UI Match database, or call its web endpoints, to do any of the above.

`ui-match verify` compares hashes and fails when one of these happened. If a finding looks wrong, say
why and let the person decide.
