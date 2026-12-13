# Video 1 script: "Your first Compose UI tests, by hand" (≈ 12 min)

**Audience:** Android developers who have never written a Compose UI test. **Language:** English.
**Companion doc:** [01-hands-on-manual-app.md](../01-hands-on-manual-app.md).
**Format:** screen recording of Android Studio + emulator, voice-over, 1920×1080. Clips marked
🎞 are the captioned clips in [`clips/`](clips/README.md); the rest are recorded live in the IDE.

## Before recording

- Open the repo in Android Studio, start an 800×480 emulator (or the head unit), build once:
  `./gradlew :manual:assembleDebug :manual:assembleDebugAndroidTest`.
- Increase the IDE font to 16 pt, hide the project tree when typing code.
- Have `MyFirstTest.kt` ready in a scratch branch so you can paste if typing goes wrong.

## Scenes

| # | Time | On screen | Narration |
|---|---|---|---|
| 1 | 0:00 | 🎞 `manual-tests-tour.mp4` (0:00–0:20): Home, carousel, Lighting, a guide | "This is Manual, an owner's guide for a luxury car on an 800 by 480 head unit. It has swipes, long-presses, sliders and timers. In the next twelve minutes we'll write UI tests for it, by hand, and run them." |
| 2 | 0:40 | Slide or doc: *find → act → assert* | "Every Compose UI test does three things: find a node, act on it, and assert something about it. Nodes come from the semantics tree, not from pixels." |
| 3 | 1:20 | `HomeScreen.kt`, highlight `ManualIconButton(... testTag(THEME_TOGGLE))` | "Here's the theme toggle. It has a content description for TalkBack, a state description, Night or Day, a click action, and a test tag. Those four things are all a test needs." |
| 4 | 2:00 | `TestTags.kt` | "All tags live in one file. The same names are the layer names in Figma, so design, app and tests speak the same language." |
| 5 | 2:30 | Type `MyFirstTest.kt` (section 2 of the doc) | "We create a compose rule, render just the Home screen with setContent, check the toggle says Night, click it, and check it says Day. Notice there's no sleep: after a click, the next finder waits until Compose is idle." |
| 6 | 4:00 | Click ▶ next to the test; green result | "Run it with the green arrow. It passes in about a second." |
| 7 | 4:20 | Change `"Day"` to `"Dawn"`, run, zoom into the failure message | "Let's break it on purpose. The message shows the node it found and its real state, Day. Learning to read this message is half the skill." |
| 8 | 5:00 | `SimulatorTest` sunroof test; then 🎞 `manual-tests-tour.mp4` (sunroof slides) | "Gestures use performTouchInput. Swipe down on the pad, and the status says Sunroof open, 100 percent. This is the same test running on the emulator." |
| 9 | 6:00 | Ambient tests: `click(percentOffset)` vs `SetProgress`; 🎞 `manual-tests-tour.mp4` (colour bar and brightness slides) | "Sliders can be moved like a finger, tapping at 62 percent, or like TalkBack, setting the exact value. The first tests the gesture, the second proves the slider is accessible." |
| 10 | 7:00 | Massage test with `mainClock.autoAdvance = false`; 🎞 `manual-tests-tour.mp4` (massage timer slide) | "The test clock is virtual. We stop it, press Start, move time forward three and a half seconds, and the timer shows 7:57. The test takes milliseconds." |
| 11 | 8:00 | Side by side: raw test vs robot test (`SunroofRobot`) | "After a few tests you repeat tags and gestures everywhere. A robot owns the how, so the test reads like the spec: launch, swipe down, assert open." |
| 12 | 9:00 | `ScreenContractTests.kt`, then the screens gallery (dark/light/max font) | "Some rules apply to every screen: dark and light theme, big fonts, labels, 64 dp touch targets, rotary focus. Four lines per screen give seven tests and a screenshot gallery." |
| 13 | 10:00 | Terminal: `SUITES=robot-tests-manual NAME=Manual scripts/run-robot.sh --test "*sunroof*"` | "To share results with the team, run the same tests through Robot Framework." |
| 14 | 10:40 | Browser on `results/log.html`: expand a test, play its video | "The report shows each test with its video, screenshot and logcat. A test that only passed on retry gets a flaky tag." |
| 15 | 11:30 | Doc "What next" | "Your turn: write the missing carousel test from the doc. In the next video, we'll let an AI agent write these tests from a Figma design, and see how to keep control of quality." |

## Editing notes

- Zoom to 150 % on code when typing; cut typing pauses.
- Lower-third captions with the test name on scenes 6–10.
- Keep each terminal command on screen for at least 3 seconds.
