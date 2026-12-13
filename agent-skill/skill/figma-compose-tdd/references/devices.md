# Devices, emulators and runs

## Run modes

| Mode | Command | Use |
|---|---|---|
| One class (fast loop) | `adb shell am instrument -w -r -e class <pkg>.<Class> <appId>.test/androidx.test.runner.AndroidJUnitRunner` | Phase 4 inner loop |
| One test | `-e class <pkg>.<Class>#<method>` | re-run a failure |
| Whole suite, batch | `./gradlew :<module>:connectedDebugAndroidTest` or `am instrument -w -r <appId>.test/…` | red run in Phase 3, final batch |
| Robot Framework engine | `NAME=<App> .github/skills/figma-compose-tdd/scripts/run-robot.sh robot-tests-<module>` | the reported run: one instrumentation per test, video, logcat, screenshots, flaky tag, `report.html`/`log.html` |
| Re-run failures only | `.github/skills/figma-compose-tdd/scripts/run-robot.sh --rerunfailed results/output.xml --output rerun.xml robot-tests-<module>` then `rebot --merge -d results results/output.xml results/rerun.xml` | emulator hiccups |

Install APKs before `am instrument`: `./gradlew :<module>:installDebug :<module>:installDebugAndroidTest`.
Turn animations off on the device: `adb shell settings put global {window_animation_scale,transition_animation_scale,animator_duration_scale} 0`.
Add `-e evidenceScreenshots true` to save `evidence/<Class>_<method>.png` for passing tests.

## Screen size

Match the Figma frame: `adb shell wm size <w>x<h>` and `adb shell wm density <dpi>` (160 = 1 px per dp).
`wm size` cannot exceed about twice the physical width; for large changes create an AVD with that
size instead. Reset with `wm size reset`.

## Headless / cloud emulators (no KVM)

- Use a small image: `system-images;android-30;aosp_atd;x86_64`.
- Start: `ANDROID_I_WANT_MY_TCG=yes emulator -avd <avd> -no-window -no-audio -accel off -no-snapshot`.
- Newer API images may ANR on app start under software CPU.
- `adb screencap`/`screenrecord` can be black: use the tests' own Compose screenshots (`pull-evidence.py`).
- Occasional `keyDispatchingTimedOut` ANR before a test starts is the emulator, not the app: re-run failures.
- Expect ~5 s per test in a batch and ~30 s per test through the Robot engine (video + one process per test).
