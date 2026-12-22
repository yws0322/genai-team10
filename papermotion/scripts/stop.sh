#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
for role in frontend backend; do
  f="storage/logs/$role.pid"
  if [ -f "$f" ]; then
    pid=$(cat "$f")
    if [[ "$pid" =~ ^[0-9]+$ ]] && [ -r "/proc/$pid/cmdline" ]; then
      cmd=$(tr '\0' ' ' <"/proc/$pid/cmdline")
      cwd=$(readlink "/proc/$pid/cwd" || true)
      if [[ "$cwd" == "$PWD" && "$cmd" =~ (npm|backend.main:app) ]]; then
        kill -TERM -- "-$pid" 2>/dev/null || true
      fi
    fi
    rm "$f"
  fi
done
