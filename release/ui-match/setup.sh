#!/bin/sh
# Installs UI Match on this computer and sets up the app repository that contains this folder. Safe to run again.
set -e
here=$(cd "$(dirname "$0")" && pwd)
env="${XDG_DATA_HOME:-$HOME/.local/share}/ui-match/env"
wheel=$(ls "$here"/ui_match-*.whl 2>/dev/null | tail -n 1)
[ -n "$wheel" ] || { echo "The ui_match .whl file is missing next to setup.sh."; exit 1; }
if [ ! -x "$env/bin/python" ]; then
  python=""
  for p in python3.13 python3.12 python3.11 python3; do
    if "$p" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then python=$p; break; fi
  done
  [ -n "$python" ] || { echo "Python 3.11 or later was not found. Install it, then run this again."; exit 1; }
  echo "Creating $env"
  "$python" -m venv "$env"
fi
echo "Installing UI Match, this takes a minute the first time"
if [ -d "$here/wheels" ]; then
  "$env/bin/python" -m pip install --quiet --disable-pip-version-check --no-index --find-links "$here/wheels" --upgrade "$wheel"
else
  "$env/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade "$wheel"
fi
UI_MATCH_LLM="$here/internal_llm.py"
export UI_MATCH_LLM
exec "$env/bin/python" -m ui_match setup --repo "$here/.." "$@"
