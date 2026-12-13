# ComposeRobot: run Compose UI tests through Robot Framework

ComposeRobot makes Robot Framework the test run engine for the app's Jetpack Compose UI tests.
`robot` itself installs the APKs, lists the tests in the androidTest APK, runs each one on the
device and writes Robot's own `report.html` / `log.html`, with each test's screenshots, video,
logcat and instrumentation output inside the log.

```
robot-tests/
├── compose_ui.compose     ← Compose tests from the test APK (one Robot suite per test class)
└── device_checks.robot    ← ordinary Robot suites run in the same run, same report
```

It is the Robot-native counterpart of ATR (`report-tool/`). Both read the same `atr.yml`, so the
device, APK paths, tag aliases, retries, video and pulled screenshot folders are set in one place.

| | ATR + rebot (`run-all-tests.ps1`) | ComposeRobot (`run-robot.sh` / `.ps1`) |
|---|---|---|
| Who runs the tests | ATR (Kotlin CLI), then Robot, then rebot merges | `robot`, in one run |
| Select tests | ATR flags | Robot flags: `--include`, `--exclude`, `--test`, `--suite`, `--rerunfailed` |
| Mix with Robot keywords | No (separate runs) | Yes: `Run Compose Test` is a keyword |
| Needs | JDK + ATR | Python + `pip install -r robot-engine/requirements.txt` |

## Quick start

```bash
pip install -r robot-engine/requirements.txt
./gradlew :app:assembleDebug :app:assembleDebugAndroidTest
export ANDROID_SERIAL=emulator-5554           # or the head unit's IP:port; overrides device.serial
scripts/run-robot.sh --exclude device         # all Compose tests; skip Pi-only checks on an emulator
scripts/run-robot.sh --include Smoke          # only tests annotated @Smoke
scripts/run-robot.sh --test "*mute*"          # by test method name
scripts/run-robot.sh --suite "Compose UI.MediaCompanionTest"
robot --rerunfailed results/output.xml ...    # standard Robot options all work
```

Windows: `.\scripts\run-robot.ps1 --include Smoke`. Open `results/log.html`.

`adb` must be on `PATH` or under `ANDROID_HOME/platform-tools`.

## How it works

1. **Parse.** Robot is started with `--parser ComposeRobot.ComposeParser`. For each `*.compose`
   file the parser reads `atr.yml`, connects to the device, installs the APKs once, and lists the
   tests with `am instrument -e log true` (nothing runs). It then builds one Robot suite per test
   class and one Robot test per method. Each tag alias in `atr.yml` (`Smoke: com.pidash.companion.Smoke`)
   is found with an annotation filter and becomes a Robot tag; every test also gets `compose`.
2. **Filter.** Robot applies `--include`, `--test`, etc. as usual, because the tests exist before
   filtering.
3. **Run.** Each test calls the keyword `Run Compose Test  pkg.Class#method`, which:
   clears logcat and the screenshot folders, starts a screen recording (scrcpy if installed,
   otherwise `adb shell screenrecord`), runs `am instrument -r -w -e class pkg.Class#method`,
   parses the result, and saves evidence under `results/compose-artifacts/tNNN-Class-method/aN/`.
4. **Report.** The keyword logs each attempt with status, message, links to logcat and
   instrumentation output, the video and the screenshots. A failed assertion fails the Robot test
   with the Compose message (for example `Failed to assert the following: (Text = [42 km/h])`).
   `@Ignore` and failed assumptions become SKIP. A test that passes on a retry passes with the tag
   `flaky` and a warning.

## A `.compose` file

```yaml
config: ../atr.yml      # path relative to this file
name: Compose UI        # optional, default: file name
```

Put `Test Tags` or `Test Timeout` in a `__init__.robot` next to it and they apply to these tests too.

## Using the keywords in your own suites

```robotframework
*** Settings ***
Library    ComposeRobot    ${CURDIR}/../atr.yml

*** Test Cases ***
Mute Works After Reboot
    Reboot Head Unit                                 # your own keyword
    Run Compose Test    com.pidash.companion.DashboardScreenTest#muteToggles
```

| Keyword | What it does |
|---|---|
| `Prepare Compose Device    install=True` | Connects, installs the APKs, finds the runner. Optional: the other keywords call it. |
| `Run Compose Test    pkg.Class#method    retries=None` | Runs one test and logs its evidence. |
| `List Compose Tests    annotation=None` | Returns the test ids in the APK, optionally only `Smoke` etc. |

## Settings used from `atr.yml`

`device.serial` (or `ANDROID_SERIAL`), `apks.app`, `apks.test`, `install`, `appPackage`,
`instrumentation`, `instrumentationArgs`, `tags`, `execution.retries`, `execution.timeoutSeconds`,
`artifacts.video` (`always` / `on-failure` / `never`), `artifacts.logcat`, `artifacts.pullPaths`,
`scrcpy.path`, `scrcpy.args`.

## Unit tests

```bash
python -m pytest robot-engine/tests
```
