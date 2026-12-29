# Behaviour cases and their tests

## The cases

One file for each screen, `ui-match/behaviour/<id>.yaml`. The person reads it on the **Test case** page, next to the picture
from Figma. Write in the language the user writes in, short, without code or tag names.

```yaml
- id: temp_up
  action: Tap + when the temperature is 24.0
  expected: It becomes 24.5
  source: user          # user: they said so. figma: drawn in the design. assumed: your guess
- id: temp_up_at_the_limit
  action: Tap + at 30
  expected: Nothing changes, + is disabled
  source: assumed
```

- One behaviour in each case. Cover each interactive layer of the spec, and each state that has its own frame.
- After the review add `test: com.example.climate.ui.ClimateScreenTest#tempUp_tapped_raisesByHalfADegree`. It must be a test in
  `src/androidTest` that runs in Robolectric and on a device. Adding `test` needs no new review, any other change does.
- `ui-match verify` fails when a case is not approved, has no `test`, or that test does not pass.

## The tests

Put them next to the project's other Compose tests, in a file of your own (`ClimateScreenTest.kt`). Never add
them to a generated `*FigmaTest.kt`. If the project has test helpers or conventions, use those.

Where the expected behaviour comes from, in this order: what the user said, the project's requirements, the
states drawn in Figma. A static frame does not say what a tap does. Test the obvious part (the button calls its callback, the
disabled button does not) and mark the rest as `assumed`. Do not invent product rules.

```kotlin
@RunWith(AndroidJUnit4::class)
class ClimateScreenTest {
    @get:Rule val rule = createComposeRule()

    @Test
    fun tempUp_tapped_callsOnTempUpOnce() {
        var calls = 0
        rule.setContent { ClimateTheme { ClimateScreen(Fixtures.default, onTempUp = { calls++ }) } }
        rule.onNodeWithTag(ClimateTags.BTN_TEMP_UP).performClick()
        assertEquals(1, calls)
    }
}
```

- `@RunWith(AndroidJUnit4::class)` is required, or Robolectric does not start.
- One test for each approved case, named `subject_condition_result`.
- Expected texts come from the spec or the requirements, never from the code you just wrote.
- Find nodes by the generated tag constants.
- For timers and animations use `rule.mainClock`, never `Thread.sleep`.
- They must fail on the empty composable with an assertion, not with a compile error or a crash.

`ui-match run --screen <id> --json` runs them on this computer, and what did not pass is in `violations`. A test that needs a real device, such as one
with UI Automator, fails there: `ui-match verify` runs all of them on the device. Tell the person which ones these are.
