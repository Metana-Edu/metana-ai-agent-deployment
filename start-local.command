#!/usr/bin/env bash
# Double-click this file on macOS, or run it from a terminal.
set -euo pipefail
TASK_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$TASK_DIR"
if [[ ! -x .venv/bin/python ]]; then
  python3 -m venv .venv
fi
if ! .venv/bin/python -c 'import fastapi, uvicorn, requests, dotenv' >/dev/null 2>&1; then
  .venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
fi
.venv/bin/python - <<'PY'
from dotenv import load_dotenv
import os
load_dotenv('.env')
key = os.getenv('LLM_API_KEY', '').strip()
if not key or key == 'your_actual_api_key_here':
    print('Playground starting. Add LLM_API_KEY to this template folder’s .env and restart to enable AI replies.')
print('Open http://127.0.0.1:8000 — press Ctrl+C to stop.')
PY
exec .venv/bin/python -m uvicorn whatsapp_server:app --host 127.0.0.1 --port 8000
