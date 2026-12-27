#!/bin/sh
# Runs UI Match without PATH changes: sh ui-match/ui-match.sh serve
exec "${XDG_DATA_HOME:-$HOME/.local/share}/ui-match/env/bin/python" -m ui_match "$@"
