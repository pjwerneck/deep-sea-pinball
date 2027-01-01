#!/usr/bin/env bash
# Install uv if it is missing, then Python and the packages of the game.
set -euo pipefail
cd "$(dirname "$0")"

export UV_INSTALL_DIR="$HOME/.local/bin"
export PATH="$PATH:$UV_INSTALL_DIR"

if ! command -v uv > /dev/null; then
    echo "Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
fi

uv sync --locked --python 3.12
echo "Ready. Run ./play.sh to start the game."
