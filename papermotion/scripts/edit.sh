#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
export PATH="$PWD/.tools/bin:$PATH"
export PM_STORAGE="$PWD/storage" PM_BACKEND_PORT=8742 PM_FRONTEND_PORT=8741 PM_BACKEND_ORIGIN=http://127.0.0.1:8742 PM_CHROME="$PWD/.tools/chrome-launcher" PM_AUTO_FIGURES=1 CUDA_VISIBLE_DEVICES= PM_GPU_ASSIGNED=0 NEXT_TELEMETRY_DISABLED=1
case "${1:-start}" in
  api)
       exec .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8742 --reload --reload-dir backend ;;
  web) exec node node_modules/next/dist/bin/next dev frontend --hostname 127.0.0.1 --port 8741 ;;
  bundle) exec node animation/render.mjs --bundle ;;
  start)
    if [ ! -f .tools/remotion-site/index.html ]; then bash scripts/edit.sh bundle; fi
    for role in api web; do
      unit="papermotion-edit-$role"
      if ! systemctl --user is-active --quiet "$unit"; then
        systemd-run --user --collect --unit="$unit" --working-directory="$PWD" /bin/bash "$PWD/scripts/edit.sh" "$role"
      fi
    done ;;
  stop) systemctl --user stop papermotion-edit-{web,api}.service ;;
  *) exit 2 ;;
esac
