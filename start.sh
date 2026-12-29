#!/usr/bin/env sh
set -e

cd "$(dirname "$0")"

PY=""

if command -v python3 >/dev/null 2>&1; then
    if python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
        PY=python3
    fi
fi

if [ -z "$PY" ] && command -v python >/dev/null 2>&1; then
    if python -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
        PY=python
    fi
fi

if [ -z "$PY" ]; then
    echo "[Toolbox] Python 3.10 or newer was not found." >&2
    echo "[Toolbox] Please install Python 3 from https://www.python.org/downloads/" >&2
    exit 1
fi

exec "$PY" -B -m toolbox "$@"
