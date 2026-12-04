#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [ ! -d ".venv_linux" ]; then
  python3 -m venv .venv_linux
fi

# shellcheck disable=SC1091
source .venv_linux/bin/activate

python -m pip install --upgrade pip >/dev/null
python -m pip install -q fastapi uvicorn numpy scipy torch pyyaml pydantic

echo ""
echo "Starting CEWSIS web classification demo..."
echo "Open: http://127.0.0.1:8000"
echo "Press Ctrl+C to stop."
echo ""

python -m uvicorn src.api.app:app --host 0.0.0.0 --port 8000
