#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.tools/bin:$PATH"
export PM_URL="${PM_URL:-http://127.0.0.1:${PM_FRONTEND_PORT:-8720}}"
export PM_CHROME="${PM_CHROME:-$(command -v google-chrome || command -v chromium || true)}"
if [ -z "${PM_FFPROBE:-}" ]; then
  if command -v ffprobe >/dev/null; then
    export PM_FFPROBE="$(command -v ffprobe)"
  elif [ ! -x .tools/bin/ffprobe ] && [ "$(uname -m)" = x86_64 ]; then
    archive=$(mktemp)
    trap 'rm -f "$archive" .tools/bin/ffprobe.new' EXIT
    curl --retry 2 -fsSL https://registry.npmjs.org/@ffprobe-installer/linux-x64/-/linux-x64-5.2.0.tgz -o "$archive"
    tar -xzOf "$archive" package/ffprobe > .tools/bin/ffprobe.new
    chmod 755 .tools/bin/ffprobe.new
    .tools/bin/ffprobe.new -version >/dev/null
    mv .tools/bin/ffprobe.new .tools/bin/ffprobe
  fi
fi
node tests/workflow.mjs
