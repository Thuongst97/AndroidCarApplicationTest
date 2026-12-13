#!/usr/bin/env bash
# Runs Compose UI tests (and any .robot suites next to them) in ONE Robot Framework run, using the
# ComposeRobot engine shipped with this skill. Run from the project root.
#
# Build the APKs first, e.g.:  ./gradlew :app:assembleDebug :app:assembleDebugAndroidTest
# Examples:
#   .github/skills/figma-compose-tdd/scripts/run-robot.sh robot-tests-app                     # all Compose tests of the suite folder
#   .github/skills/figma-compose-tdd/scripts/run-robot.sh --include Smoke robot-tests-app     # only @Smoke tests
#   .github/skills/figma-compose-tdd/scripts/run-robot.sh --test "*bookmark*" robot-tests-app # by name
#   robot --rerunfailed results/output.xml ...                       # any robot option works
# Env: ANDROID_SERIAL (device), NAME (report title), OUTDIR (default results), PYTHON.
# Report: $OUTDIR/report.html, $OUTDIR/log.html
set -euo pipefail
SKILL_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
if [ "$#" -eq 0 ]; then
  echo "usage: $0 [robot options] <suite folder or .compose file>" >&2
  exit 2
fi
exec "$PYTHON" -m robot --pythonpath "$SKILL_DIR/engine" --parser ComposeRobot.ComposeParser \
  --name "${NAME:-Compose UI}" --outputdir "${OUTDIR:-results}" --tagstatexclude compose "$@"
