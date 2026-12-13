# Manual app: results (plan step 3)

**Status: all 103 locked tests pass.** Tests were reviewed and locked by the owner
(`manual/tests.lock.json`); `python scripts/test-lock.py check --module manual` prints
`OK: 22 locked files unchanged.`

## Test runs (ATD API 30 emulator, software CPU)

| Run | Result |
|---|---|
| Batch `am instrument`, 800×480 | 103 / 103 pass (~10 min) |
| Robot Framework engine (`SUITES=robot-tests-manual NAME=Manual scripts/run-robot.sh`), one instrumentation per test, video on | 95 / 103 first pass; the 8 failures were all emulator ANRs (`keyDispatchingTimedOut`) before the test started. `--rerunfailed` twice → merged report 103 / 103 pass |

The Robot run was made at 640×480 (the AVD then had a 320×640 screen and `wm size` cannot exceed
2× its width). The AVD was then set to a real 800×480 screen (`hw.lcd.*` in `config.ini`) and the
final batch run above was made there, after the layout fixes below.

## UI vs Figma

`python scripts/ui-diff.py --actual <shots> --reference doc/manual-app/figma --out ui-diff`

| Screen | Differing pixels | Limit | Result |
|---|---|---|---|
| 01 Home (whole app with rail, from `NavigationTest` evidence screenshot) | 7.29 % | 8 % | PASS |

Before the fix Home was 16.1 % (featured card and tiles were shorter than in Figma). Fixed by
matching Figma spacing: 24 dp content padding, 150 dp featured card, 88 dp tiles, 80 dp rail items.
The remaining difference is mostly text: the app shows the real guide counts from the catalog
(Figma has placeholder counts) and the platform font instead of Inter.

Sunroof and Ambient were compared side by side (`figma-vs-app.png`) and the sliders and success
banner were adjusted to match. Their tests render the screen without the rail, so no pixel score
for them; only 3 Figma frames are exported (`doc/manual-app/figma/`) to save Figma API calls.

Screenshots: headless emulator `adb screencap` returns black, so the evidence screenshots the tests
save themselves (Compose `captureToImage`) are used.
