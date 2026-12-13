#!/usr/bin/env bash
# Runs Compose UI tests and Robot suites in ONE Robot Framework run (robot-engine/ComposeRobot).
# Build the APKs first:  ./gradlew :app:assembleDebug :app:assembleDebugAndroidTest
# Examples:
#   scripts/run-robot.sh                                   # everything under robot-tests/
#   scripts/run-robot.sh --include Smoke                   # only @Smoke Compose tests (+ tagged Robot tests)
#   scripts/run-robot.sh --test "*mute*"                   # by name
#   scripts/run-robot.sh --exclude device                  # skip Pi-only checks (e.g. on an emulator)
#   ANDROID_SERIAL=emulator-5554 scripts/run-robot.sh      # pick the device
#   SUITES=robot-tests-manual NAME=Manual scripts/run-robot.sh   # the Manual sample app
# Report: results/report.html, results/log.html
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHON="${PYTHON:-python3}"
exec "$PYTHON" -m robot --pythonpath robot-engine --parser ComposeRobot.ComposeParser \
  --name "${NAME:-Pi-Dash}" --outputdir results --tagstatexclude compose "$@" "${SUITES:-robot-tests}"
