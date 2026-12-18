#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}"

if [ -x "$SCRIPT_DIR/.venv/bin/python" ]; then
    exec "$SCRIPT_DIR/.venv/bin/python" "$SCRIPT_DIR/tests/manual/mdr_qml_preview.py" "$@"
fi

if python3 -c "import PySide6, aiohttp, qrcode" >/dev/null 2>&1; then
    exec python3 "$SCRIPT_DIR/tests/manual/mdr_qml_preview.py" "$@"
fi

exec python3 "$SCRIPT_DIR/tests/manual/mdr_qml_preview.py" "$@"
