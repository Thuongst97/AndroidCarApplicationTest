# Compose UI test standard

Four layers; only the bottom two are written per screen.

| Layer | Where | What |
|---|---|---|
| ① Generic framework | `androidTest/<pkg>/testing/` (from `scaffold.py`, never edited per app) | `AppComposeRule` (theme, font scale, screenshot on failure, rotary helpers, observe mode), `BaseRobot`, `UiStandards`, `ScreenContractTest`, `Screenshots`, `Matchers` |
| ② App layer | `<App>TestSupport.kt` | `<App>TestConfig` (theme wrapper, min touch target, max font scale), `<app>ComposeRule()`, `<App>ScreenContract` (+ required tags), `Calls`, `TestData` |
| ③ Robots | `robots/<Screen>Robot.kt` | the *how*: tags, gestures, semantics. Verbs `tapX`/`swipeX`, checks `assertX` |
| ④ Tests | `<Screen>Test.kt`, `ScreenContractTests.kt` | the *what*: Given / When / Then via robot calls only |

## Rules for a behaviour test

| Rule | Standard |
|---|---|
| Rule | `@get:Rule val rule = <app>ComposeRule()`. Never `createComposeRule()` directly |
| Name | `subject_condition_expectedResult`, e.g. `featuredPager_swipedLeft_movesActiveDotToSecondCard` |
| Body | Given / When / Then; one behaviour per test |
| Selectors | Only inside robots. Tests never call `onNodeWithTag` |
| Checks | A check verifies every aspect of one state (text + state description + selection) |
| Expected values | Literal values from Figma/UX spec (`"Step 2 of 4"`), not values computed by app code |
| Fixtures | `TestData`, built from the app's real sample data so ids and texts agree |
| Callbacks | `Calls<T>` recorder in the robot; assert with `assertOpened(id)` |
| State | `launch { }` content may hold `mutableStateOf` so a test can change state mid-test |
| Async values | read inside `rule.runOnIdle { }` |
| Timers, snackbars, countdowns | `rule.mainClock.autoAdvance = false` then `advanceTimeBy(ms)` |
| Gestures | `performTouchInput { swipeLeft() / swipeDown() / longClick() / click(percentOffset(0.62f, 0.5f)) }` |
| Text input | `performTextInput("light")`, `performImeAction()` |
| Focus / rotary | `rule.enableRotaryInput()` then `rule.rotate(n)` |
| Generic checks | never written per test: they come from the screen's contract class |

## Screen contract (one class per screen, ~3 lines)

`class HomeScreenContractTest : <App>ScreenContract() { requiredTags = …; Content() = HomeScreen(sample) }`
gives 7 tests: renders dark / light / max font (each saves `screens/<Screen>_<variant>.png`),
clickables have accessible labels, clickables ≥ min touch target, clickables reachable by rotary/D-pad,
required tags from UX_SPEC §6 shown.

No rotary/D-pad in the product? Keep the check anyway (keyboard and Switch Access users use the same
focus order) or override it in `<App>ScreenContract` and say so in TEST_PLAN.md.

## Red-phase quality bar (before asking for review)

- Compiles against the stub screens (final signatures, stub bodies render only the root tag).
- Every behaviour test fails with `AssertionError` (node missing, wrong text/state), never a
  compile error, `NoSuchMethodError` or crash.
- Tests that pass on stubs are listed and explained (generic contract checks with nothing to check
  yet, "must not exist" checks).
- Every §7 acceptance check maps to ≥ 1 test; every screen has a contract class.

## Common failures and fixes

| Symptom | Cause / fix |
|---|---|
| `IllegalStateException: No compose hierarchies found` | Activity/content not set; call `launch()` first |
| Node found but `assertIsDisplayed` fails | Off-screen in a lazy list: `scrollTo(container, target)` first |
| Two nodes match a tag | Tag reused in a list: use `<name>_<id>` tags |
| Text assertion fails on merged node | Use `useUnmergedTree = true` (`node(tag, unmerged = true)`) |
| Flaky timer test | Clock not controlled: `autoAdvance = false` + `advanceTimeBy` |
| Contract touch-target failure | Give the clickable `Modifier.sizeIn(minWidth = X.dp, minHeight = X.dp)` |
| Icon button label failure | `contentDescription` on the Icon or `semantics { contentDescription = … }` on the clickable |
