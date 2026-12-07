#!/usr/bin/env sh
# JARVIS launcher for macOS: double-click it in Finder (first time: right-click -> Open).
# First time:  python3 -m venv .venv && . .venv/bin/activate && python setup.py
cd "$(dirname "$0")" || exit 1
export PYTHONIOENCODING=utf-8
if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=$(command -v python3 || command -v python); fi
exec "$PY" main.py "$@"
