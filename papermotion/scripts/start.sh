#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
export PATH="$ROOT/.tools/bin:$PATH"
export NEXT_TELEMETRY_DISABLED=1
mkdir -p storage/logs
python="$ROOT/.venv/bin/python"
# Parse env as data. Do not source arbitrary shell code from a dotenv file.
if [ -f .env ]; then
  while IFS= read -r -d '' env_name && IFS= read -r -d '' env_value; do
    case "$env_name" in
      PM_*|WAN_*|QWEN_*|LLM_PROVIDER|ANTHROPIC_API_KEY|ANTHROPIC_MODEL|CUDA_VISIBLE_DEVICES)
        if [[ ! -v "$env_name" ]]; then export "$env_name=$env_value"; fi;;
    esac
  done < <("$python" -c 'from dotenv import dotenv_values; import sys
for k,v in dotenv_values(".env",interpolate=False).items():
    if v is not None: sys.stdout.buffer.write(k.encode()+b"\0"+v.encode()+b"\0")')
fi
export PM_BACKEND_PORT="${PM_BACKEND_PORT:-8742}"
export PM_FRONTEND_PORT="${PM_FRONTEND_PORT:-8741}"
export PM_BACKEND_ORIGIN="${PM_BACKEND_ORIGIN:-http://127.0.0.1:$PM_BACKEND_PORT}"
if [ -z "${PM_CHROME:-}" ]; then
  if [ -x "$ROOT/.tools/chrome-launcher" ]; then
    PM_CHROME="$ROOT/.tools/chrome-launcher"
  else
    PM_CHROME="$(command -v google-chrome || command -v chromium || true)"
  fi
  export PM_CHROME
fi
case "${1:-}" in
  backend)
    exec "$python" -m uvicorn backend.main:app --host 127.0.0.1 --port "$PM_BACKEND_PORT"
    ;;
  web|build)
    export PM_NEXT_DIST_DIR=.next-production
    if [ "$1" = build ]; then
      exec env -u ANTHROPIC_API_KEY npm run build -w frontend
    fi
    exec env -u ANTHROPIC_API_KEY node node_modules/next/dist/bin/next start frontend --hostname 127.0.0.1 --port "$PM_FRONTEND_PORT"
    ;;
  '') ;;
  *) echo 'Usage: scripts/start.sh [backend|build|web]' >&2; exit 2;;
esac
for role in backend frontend; do
  f="storage/logs/$role.pid"
  if [ -s "$f" ] && kill -0 "$(cat "$f")" 2>/dev/null; then
    echo "PaperMotion already running. Use scripts/stop.sh before restarting."
    exit 1
  fi
done
setsid "$python" -m uvicorn backend.main:app --host 127.0.0.1 --port "$PM_BACKEND_PORT" </dev/null >storage/logs/backend.log 2>&1 &
back=$!
echo "$back" >storage/logs/backend.pid
setsid env -u ANTHROPIC_API_KEY npm run dev -w frontend -- --port "$PM_FRONTEND_PORT" </dev/null >storage/logs/frontend.log 2>&1 &
front=$!
echo "$front" >storage/logs/frontend.pid
for i in $(seq 1 40); do
  if curl -fsS --max-time 3 "http://127.0.0.1:$PM_BACKEND_PORT/api/config" >/dev/null 2>&1 &&
     curl -fsS --max-time 7 "http://127.0.0.1:$PM_FRONTEND_PORT" >/dev/null 2>&1; then
    echo "PaperMotion is running at http://127.0.0.1:$PM_FRONTEND_PORT"
    exit 0
  fi
  if ! kill -0 "$back" 2>/dev/null || ! kill -0 "$front" 2>/dev/null; then break; fi
  sleep 1
done
echo 'Startup failed. Check storage/logs/backend.log and storage/logs/frontend.log.' >&2
exit 1
