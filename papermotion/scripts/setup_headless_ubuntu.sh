#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
root="$PWD"
mkdir -p .tools/chrome-debs .tools/chrome-libs
(
  cd .tools/chrome-debs
  apt-get -o Acquire::Retries=2 download libatk1.0-0 libatk-bridge2.0-0 libxcomposite1 libxdamage1 \
    libxrandr2 libxkbcommon0 libasound2 libatspi2.0-0 libxtst6 libcups2 libcairo2 libpango-1.0-0 \
    libxrender1 libxi6 libpixman-1-0 libdatrie1 libthai0 libthai-data libgraphite2-3 \
    libxcb-render0 libxcb-shm0 libavahi-common3 libavahi-client3 libharfbuzz0b
  for deb in *.deb; do dpkg-deb -x "$deb" ../chrome-libs; done
)
cat > .tools/chrome-launcher <<'WRAPPER'
#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
export LD_LIBRARY_PATH="$root/.tools/chrome-libs/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
cache="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
shopt -s nullglob
browsers=("$cache"/chromium-*/chrome-linux64/chrome)
if (("${#browsers[@]}"==0)); then
  echo 'Playwright Chromium is missing. Run scripts/setup.sh first.' >&2
  exit 1
fi
exec "${browsers[-1]}" "$@"
WRAPPER
chmod 755 .tools/chrome-launcher
"$root/.tools/chrome-launcher" --version
