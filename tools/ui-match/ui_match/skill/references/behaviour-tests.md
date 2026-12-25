# Behaviour tests

Put them next to the project's other Compose tests, in a file of your own (`ClimateScreenTest.kt`). Never add
them to a generated `*FigmaTest.kt`. If the project has test helpers or conventions, use those.

Where the expected behaviour comes from, in this order: what the user said, the project's requirements, the
states drawn in Figma. A static frame does not say what a tap does. Test the obvious part (the button calls its callback, the
disabled button does not) and list the rest as an assumption. Do not invent product rules.

```kotlin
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

- One behaviour per test, named `subject_condition_result`.
- Cover each interactive layer of the spec at least once, and each state that has its own frame.
- Expected texts come from the spec or the requirements, never from the code you just wrote.
- Find nodes by the generated tag constants.
- For timers and animations use `rule.mainClock`, never `Thread.sleep`.
- They must fail on the empty composable with an assertion, not with a compile error or a crash.

Run one class:

```
./gradlew :app:connectedDebugAndroidTest -Pandroid.testInstrumentationRunnerArguments.class=com.example.climate.ui.ClimateScreenTest
```

(`gradlew.bat` on Windows. With several devices set `ANDROID_SERIAL` first.) `ui-match verify` runs all of them again.
