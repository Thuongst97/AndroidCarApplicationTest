#!/bin/sh
# Installs agent-robot into the Python that runs your Robot tests. Safe to run again.
# Another Python than the one in PATH:  sh setup.sh /path/to/venv/bin/python
here=$(cd "$(dirname "$0")" && pwd)
if [ -n "$1" ]; then py=$1; elif [ -n "$VIRTUAL_ENV" ]; then py=$VIRTUAL_ENV/bin/python; else py=python3; fi
if ! "$py" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
  echo "\"$py\" is not Python 3.11 or later. Install it, or give the path: sh setup.sh /path/to/python"
  exit 1
fi
exec "$py" "$here/install.py"
