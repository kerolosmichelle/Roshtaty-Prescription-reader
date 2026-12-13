#!/usr/bin/env bash
# Start Roshtaty on macOS or Linux. Run ./setup.sh first.

set -u
cd "$(dirname "$0")" || exit 1
ROOT="$(pwd)"

if [ ! -x ".venv/bin/python" ]; then
    printf 'No virtual environment found in .venv.\nRun ./setup.sh first.\n' >&2
    exit 1
fi

PORT="${PORT:-5000}"
printf 'Starting Roshtaty on http://127.0.0.1:%s\n' "$PORT"
printf 'Open that address in your browser. Press Ctrl+C to stop.\n\n'

cd backend || exit 1
exec "$ROOT/.venv/bin/python" app.py
