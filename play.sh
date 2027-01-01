#!/usr/bin/env bash
# Start the game.
set -euo pipefail
cd "$(dirname "$0")"

if [[ ! -x .venv/bin/python ]]; then
    echo "The game is not set up. Run ./setup.sh first." >&2
    exit 1
fi

exec .venv/bin/python -m pinball
