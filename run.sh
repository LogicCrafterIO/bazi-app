#!/usr/bin/env bash
# Start the BaZi web app.
# Configuration via environment variables:
#   OLLAMA_BASE_URL  (default https://ollama.com/v1)
#   OLLAMA_API_KEY   (required for the hosted endpoint)
#   OLLAMA_MODEL     (default glm-5.3-flash)
#   PORT             (default 5000)
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d venv ]; then
  echo "Creating virtual environment..."
  python3 -m venv venv
  ./venv/bin/pip install -r requirements.txt
fi

export OLLAMA_BASE_URL="${OLLAMA_BASE_URL:-https://ollama.com/v1}"
export OLLAMA_API_KEY="${OLLAMA_API_KEY:-}"
export OLLAMA_MODEL="${OLLAMA_MODEL:-glm-5.3-flash}"
export PORT="${PORT:-5000}"

echo "Starting BaZi app on http://localhost:${PORT} (model: ${OLLAMA_MODEL})"
exec ./venv/bin/python -m bazi_app.app
