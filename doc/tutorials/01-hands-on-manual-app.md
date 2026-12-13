# Hands-on: write Compose UI tests by hand (Manual app)

A practical workshop for beginners. You write real tests for a real app, the **Manual** sample app
in [`manual/`](../../manual) (an owner's guide for a luxury car on an 800×480 head unit), run them,
and read the results in the Robot Framework report.

> New to Compose testing? Read chapters 1 to 4 of the
> [beginner course](../compose-test-guideline/README.md) first (about 2 hours). This workshop puts
> them into practice.

**Time:** about 2 hours. **You need:** Android Studio or the command line, an emulator or device,
and this repository.

| Step | You will learn | Example in the repo |
|---|---|---|
| 0 | Build and run the app and its tests | – |
| 1 | Read the screen as a semantics tree | `HomeScreen.kt` |
| 2 | Find, tap and check: your first test | `HomeTest` |
| 3 | Swipes and long-press | `SimulatorTest`, `CategoryTest` |
| 4 | Sliders: finger vs accessibility action | `SimulatorTest` (ambient) |
| 5 | Typing text | `SearchSavedTest` |
| 6 | Controlling time (snackbars, timers) | `CategoryTest`, `SimulatorTest` (massage) |
| 7 | Robots: keep tests readable | `robots/` |
| 8 | Contract tests: UI standards for free | `ScreenContractTests.kt` |
| 9 | Run through Robot Framework and read the report | `robot-tests-manual/` |

---

## 0. Build and run

```bash
./gradlew :manual:assembleDebug :manual:assembleDebugAndroidTest   # app + test APKs
./gradlew :manual:connectedDebugAndroidTest                        # run all tests (device/emulator connected)
```

Run one class while you work (faster):

```bash
adb install -r -t manual/build/outputs/apk/debug/manual-debug.apk
adb install -r -t manual/build/outputs/apk/androidTest/debug/manual-debug-androidTest.apk
adb shell am instrument -w -e class com.aurelia.manual.HomeTest \
  com.aurelia.manual.test/androidx.test.runner.AndroidJUnitRunner
```

In Android Studio: open `manual/src/androidTest/.../HomeTest.kt` and click the green ▶ next to a test.

## 1. The screen as a semantics tree

A Compose test never looks at pixels. It looks at the **semantics tree**: one node per meaningful
element, with properties like text, `testTag`, `contentDescription`, `selected`, `stateDescription`
and actions like click or set-progress.

Open [`HomeScreen.kt`](../../manual/src/main/java/com/aurelia/manual/ui/screens/HomeScreen.kt). The theme
toggle is declared like this (through `ManualIconButton`):

```kotlin
ManualIconButton(
    icon = if (darkTheme) Icons.Outlined.DarkMode else Icons.Outlined.LightMode,
    description = "Day or night theme",          // → contentDescription
    state = if (darkTheme) "Night" else "Day",    // → stateDescription
    onClick = onToggleTheme,                      // → click action
    modifier = Modifier.testTag(TestTags.THEME_TOGGLE),  // → testTag "theme_toggle"
)
```

So the test can find the node by tag, tap it, and check its state, all without knowing about icons
or colours. **Rule:** every element a test touches gets a `testTag`. The Manual app keeps all tags in
one file, [`TestTags.kt`](../../manual/src/main/java/com/aurelia/manual/ui/TestTags.kt): the *test
contract* shared by the design (Figma layer names), the app and the tests.

**Try it:** print the tree. Add this line to any test and read the output in Logcat (tag `printToLog`):

```kotlin
rule.onRoot().printToLog("TREE")
```

## 2. Your first test: find → act → assert

Create `manual/src/androidTest/java/com/aurelia/manual/MyFirstTest.kt`:

```kotlin
@RunWith(AndroidJUnit4::class)
class MyFirstTest {
    @get:Rule val rule = createComposeRule()

    @Test
    fun themeToggle_tapped_switchesNightToDay() {
        // Given: the Home screen in night mode
        var dark by mutableStateOf(true)
        rule.setContent {
            ManualTheme(darkTheme = dark) {
                HomeScreen(
                    categories = ManualCatalog.categories,
                    featured = ManualCatalog.featured,
                    darkTheme = dark,
                    onCategory = {}, onFeature = {},
                    onToggleTheme = { dark = !dark },
                )
            }
        }
        rule.onNodeWithTag("theme_toggle").assert(hasStateDescription("Night"))

        // When
        rule.onNodeWithTag("theme_toggle").performClick()

        // Then
        rule.onNodeWithTag("theme_toggle").assert(hasStateDescription("Day"))
    }
}
```

Three things to notice:

1. **`setContent`** renders only what you give it. You test a screen on its own, with fake data and
   callbacks you control.
2. **No sleeps.** After `performClick()`, the next finder waits until Compose is idle
   (recomposed, animations done). This is why Compose tests are fast and stable.
3. **Name = `subject_condition_expectedResult`**, body = Given / When / Then.

**Check a callback** instead of a state: record the call and assert on it.

```kotlin
var opened: String? = null
rule.setContent { /* … */ onCategory = { opened = it } /* … */ }
rule.onNodeWithTag("category_lighting").performClick()
assertEquals("lighting", opened)
```

**Make it fail on purpose** (change `"Day"` to `"Dawn"`) and read the message: Compose prints the
node it found and its properties. Reading failures is half of the skill.

## 3. Gestures: swipe and long-press

Gestures go through `performTouchInput { … }`, which injects real touch events into the node.

**Sunroof simulator: swipe down on the pad opens the roof**
([`SimulatorTest`](../../manual/src/androidTest/java/com/aurelia/manual/SimulatorTest.kt)):

```kotlin
rule.setContent { ManualTheme { SunroofSimulator(onBack = {}) } }

rule.onNodeWithTag("sunroof_pad").performTouchInput { swipeDown() }

rule.onNodeWithTag("sunroof_status").assertTextEquals("Sunroof open · 100%")
rule.onNodeWithTag("sim_success").assertIsDisplayed()
```

**Carousel: swipe left moves to the next card** (Home):

```kotlin
rule.onNodeWithTag("featured_pager").performTouchInput { swipeLeft() }
rule.onNodeWithTag("featured_dot_1").assertIsSelected()
```

**Long-press bookmarks a guide** (Category):

```kotlin
rule.onNodeWithTag("feature_card_ambient").performTouchInput { longClick() }
rule.onNodeWithTag("bookmark_ambient").assert(hasStateDescription("Saved"))
```

Other gestures: `click(percentOffset(0.62f, 0.5f))`, `swipe(start, end, durationMillis)`,
`pinch(…)`, `doubleClick()`. See [chapter 4](../compose-test-guideline/04-finders-actions-assertions.md).

## 4. Sliders: finger or accessibility action?

The Ambient light simulator has two sliders. There are two ways to move a slider in a test:

```kotlin
// Like a finger: tap at 62 % of the hue bar → "Ice blue"
rule.onNodeWithTag("hue_slider").performTouchInput { click(percentOffset(0.62f, 0.5f)) }
rule.onNodeWithTag("ambient_value").assertTextEquals("Ice blue · 70%")

// Like TalkBack or a rotary knob: set the value through semantics → exact
rule.onNodeWithTag("brightness_slider").performSemanticsAction(SemanticsActions.SetProgress) { it(0.4f) }
rule.onNodeWithTag("ambient_value").assertTextEquals("Copper · 40%")
```

The touch version also checks the gesture handling; the semantics version gives exact values and
proves the slider is accessible. Use both on purpose.

## 5. Typing text

```kotlin
rule.onNodeWithTag("search_field").performTextInput("light")
rule.onNodeWithTag("result_ambient").assertIsDisplayed()

rule.onNodeWithTag("search_field").performTextReplacement("xyz")
rule.onNodeWithTag("no_results").assertIsDisplayed()
```

## 6. Controlling time

The test clock (`rule.mainClock`) is **virtual**. By default it auto-advances until the UI is idle,
which is great for animations but skips straight past anything that *waits*: a snackbar that
disappears after 4 s, or a countdown. Take control:

```kotlin
// Massage timer: 08:00 → 07:57 after 3.5 virtual seconds
rule.mainClock.autoAdvance = false
rule.onNodeWithTag("massage_toggle").performClick()
rule.mainClock.advanceTimeBy(3_500)
rule.onNodeWithTag("massage_timer").assertTextEquals("07:57")
```

The test runs in milliseconds even though the app "waited" 3.5 seconds. The same trick keeps the
Undo snackbar on screen in `CategoryTest.snackbarUndo_tapped_removesBookmarkAgain`.

## 7. Robots: keep tests readable

After a few tests you repeat the same tags and gestures everywhere. A **robot** owns the *how*
(tags, gestures), so the test only says the *what*. Compare with the real test
([`SimulatorTest`](../../manual/src/androidTest/java/com/aurelia/manual/SimulatorTest.kt) and
[`SimulatorRobots.kt`](../../manual/src/androidTest/java/com/aurelia/manual/robots/SimulatorRobots.kt)):

```kotlin
@Test
fun sunroofPad_swipedDown_opensFullyAndShowsSuccess() = rule.sunroof {
    launch()

    swipeDownOnPad()

    assertStatus("Sunroof open · 100%")
    assertSuccessShown()
}
```

```kotlin
class SunroofRobot(rule: AppComposeRule) : BaseRobot(rule) {
    fun launch() = rule.setContent { SunroofSimulator(onBack = {}) }
    fun swipeDownOnPad() { node(TestTags.SUNROOF_PAD).performTouchInput { swipeDown() }; rule.observe() }
    fun assertStatus(text: String) = assertText(TestTags.SUNROOF_STATUS, text)
    fun assertSuccessShown() = assertDisplayed(TestTags.SIM_SUCCESS)
}
fun AppComposeRule.sunroof(block: SunroofRobot.() -> Unit) = SunroofRobot(this).block()
```

If the pad moves or the gesture changes, you fix one robot, not twenty tests.

`rule` here is `manualComposeRule()` from
[`ManualTestSupport.kt`](../../manual/src/androidTest/java/com/aurelia/manual/ManualTestSupport.kt):
a normal Compose rule plus the app theme, screenshots on failure and rotary helpers.

## 8. Contract tests: UI standards for free

Some rules apply to **every** screen: works in dark and light theme, works at 1.3× font, every
clickable has a label for TalkBack, every clickable is at least 64 dp (car touch target), every
clickable can be reached with the rotary knob. Writing these per screen would be boring, so one
base class does it:

```kotlin
class SunroofSimulatorContractTest : ManualScreenContract() {
    override val requiredTags = listOf(TestTags.SIM_SUNROOF, TestTags.BACK, TestTags.SUNROOF_PAD,
        TestTags.SUNROOF_STATUS, TestTags.SIM_GOAL)
    @Composable override fun Content() = SunroofSimulator(onBack = {})
}
```

These 4 lines give 7 tests. Each also saves a screenshot (`screens/SunroofSimulator_dark.png`, …),
so every run gives you a gallery of all screens in both themes.

**Exercise:** shrink the back button to 48 dp in `Components.kt` and run
`SunroofSimulatorContractTest`. Read the failure, then undo the change.

## 9. Run through Robot Framework and read the report

Robot Framework gives you a report your whole team can read, with a video, screenshots and logcat
for every test.

```bash
pip install -r robot-engine/requirements.txt
SUITES=robot-tests-manual NAME=Manual scripts/run-robot.sh               # all Manual tests
SUITES=robot-tests-manual NAME=Manual scripts/run-robot.sh --test "*sunroof*"
```

Windows PowerShell:

```powershell
$env:SUITES="robot-tests-manual"; $env:NAME="Manual"; .\scripts\run-robot.ps1
```

Open `results/report.html` (summary) and `results/log.html` (details). In the log, expand a test:
you see the instrumentation output, the video of the test on the device, the evidence screenshot
and the logcat. A test that passed only on retry is tagged `flaky`.

## What next

- Write the missing test: *swiping right on the first featured card stays on card 1*.
- Read [The Figma → Compose agent](02-the-figma-to-compose-agent.md) to see how an AI agent writes
  these tests from a design, and how you keep control of quality.
