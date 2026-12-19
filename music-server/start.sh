#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"
export HOST="${HOST:-127.0.0.1}"
export PORT="${PORT:-5174}"
exec node server.mjs
