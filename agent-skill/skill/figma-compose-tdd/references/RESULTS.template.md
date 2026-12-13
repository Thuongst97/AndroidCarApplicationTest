# __APP__: results

**Status: <n> / <n> locked tests pass. UI diff <x> % (limit <t> %).**

`python .github/skills/figma-compose-tdd/scripts/test-lock.py check --module __MODULE__` → `OK: <n> locked files unchanged (approved by <owner>).`

## Test runs

| Run | Device | Result |
|---|---|---|
| Batch `am instrument` | <device, size> | <n>/<n> |
| Robot Framework (`run-robot.sh robot-tests-__MODULE__`) | | <n>/<n>; flaky: <list or none> |

Report: `results/report.html`, `results/log.html` (video, logcat, screenshots per test).

## UI vs Figma

`python .github/skills/figma-compose-tdd/scripts/ui-diff.py --actual shots --reference __DOC__/figma --out ui-diff --threshold <t>`

| Screen | Differing pixels | Limit | Result |
|---|---|---|---|

What was fixed to get under the limit, and what remains (fonts, placeholder data, …).

## Deviations and open items

- <anything not done, with the reason>
