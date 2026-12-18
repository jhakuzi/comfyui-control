#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}"

if [ -n "${PREVIEW_PYTHON:-}" ] && [ -x "$PREVIEW_PYTHON" ]; then
    exec "$PREVIEW_PYTHON" "$SCRIPT_DIR/tests/manual/mdr_render_preview.py" "$@"
fi

if python3 -c "import PySide6, aiohttp, qrcode" >/dev/null 2>&1; then
    exec python3 "$SCRIPT_DIR/tests/manual/mdr_render_preview.py" "$@"
fi

if [ ! -x "$SCRIPT_DIR/.venv/bin/python" ]; then
    echo "Preparing isolated preview environment in $SCRIPT_DIR/.venv ..."
    python3 -m venv --system-site-packages "$SCRIPT_DIR/.venv"
    "$SCRIPT_DIR/.venv/bin/python" -m pip install --quiet -e "$SCRIPT_DIR"
fi

exec "$SCRIPT_DIR/.venv/bin/python" "$SCRIPT_DIR/tests/manual/mdr_render_preview.py" "$@"
