#!/usr/bin/env bash
# Start Game Factory API + Next.js operator UI for local generation.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

API_HOST="${GAMEFACTORY_HOST:-127.0.0.1}"
API_PORT="${GAMEFACTORY_PORT:-8000}"
WEB_PORT="${GAMEFACTORY_WEB_PORT:-3100}"

if [[ ! -x "$ROOT/.venv/bin/python" ]]; then
  echo "Missing .venv. Create it and install the package first." >&2
  exit 1
fi

if [[ ! -d "$ROOT/web/node_modules" ]]; then
  echo "Installing web dependencies…"
  (cd "$ROOT/web" && npm install)
fi

cleanup() {
  [[ -n "${API_PID:-}" ]] && kill "$API_PID" 2>/dev/null || true
  [[ -n "${WEB_PID:-}" ]] && kill "$WEB_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "API  http://${API_HOST}:${API_PORT}"
echo "UI   http://localhost:${WEB_PORT}"
echo "Press Ctrl+C to stop both."

"$ROOT/.venv/bin/python" -m gamefactory.cli serve --host "$API_HOST" --port "$API_PORT" &
API_PID=$!

# Wait until the API answers /api/config (or fail after ~30s).
for _ in $(seq 1 60); do
  if curl -sf "http://${API_HOST}:${API_PORT}/api/config" >/dev/null; then
    break
  fi
  if ! kill -0 "$API_PID" 2>/dev/null; then
    echo "API process exited before becoming ready." >&2
    exit 1
  fi
  sleep 0.5
done

(cd "$ROOT/web" && NEXT_PUBLIC_BACKEND_URL="http://${API_HOST}:${API_PORT}" npm run dev -- -p "$WEB_PORT") &
WEB_PID=$!

wait
