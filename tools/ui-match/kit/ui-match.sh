#!/bin/sh
# Opens the web app. With a command it runs that: sh ui-match/ui-match.sh --help
UI_MATCH_LLM="$(cd "$(dirname "$0")" && pwd)/internal_llm.py"
export UI_MATCH_LLM
python="${XDG_DATA_HOME:-$HOME/.local/share}/ui-match/env/bin/python"
[ -x "$python" ] || { echo "UI Match is not installed on this computer yet. Run setup.sh in this folder first."; exit 1; }
exec "$python" -m ui_match "$@"
