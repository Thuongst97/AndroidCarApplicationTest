#!/bin/sh
# Runs UI Match without PATH changes: sh ui-match/ui-match.sh serve
UI_MATCH_LLM="$(cd "$(dirname "$0")" && pwd)/internal_llm.py"
export UI_MATCH_LLM
exec "${XDG_DATA_HOME:-$HOME/.local/share}/ui-match/env/bin/python" -m ui_match "$@"
