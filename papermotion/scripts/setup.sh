#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
mkdir -p .tools storage/samples
if [ ! -x .tools/bin/node ]; then
  arch=$(uname -m)
  case "$arch" in x86_64) npm_arch=x64;; aarch64) npm_arch=arm64;; *) echo "Unsupported architecture: $arch"; exit 1;; esac
  version=22.22.0
  curl --retry 2 -fsSL "https://registry.npmjs.org/node-linux-$npm_arch/-/node-linux-$npm_arch-$version.tgz"     | tar -xz --strip-components=1 -C .tools
fi
if [ ! -x .tools/bin/npm ]; then
  mkdir -p .tools/npm
  curl --retry 2 -fsSL https://registry.npmjs.org/npm/-/npm-10.9.4.tgz | tar -xz --strip-components=1 -C .tools/npm
  ln -sfn ../npm/bin/npm-cli.js .tools/bin/npm
fi
export PATH="$ROOT/.tools/bin:$PATH"
export NEXT_TELEMETRY_DISABLED=1
if [ ! -x .venv/bin/pip ]; then
  python3 -m venv .venv || {
    python3 -m venv --without-pip .venv
    curl --retry 2 -fsSL https://bootstrap.pypa.io/get-pip.py -o .tools/get-pip.py
    .venv/bin/python .tools/get-pip.py
  }
fi
.venv/bin/python -m pip install -r backend/requirements.txt
npm ci --no-audit --no-fund
node animation/render.mjs --bundle
if ! command -v google-chrome >/dev/null && ! command -v chromium >/dev/null; then
  node node_modules/playwright/cli.js install chromium
fi
if [ ! -s storage/samples/ddim.pdf ]; then
  curl --retry 2 -fsSL https://arxiv.org/pdf/2010.02502 -o storage/samples/ddim.pdf
fi
printf '\nPaperMotion dependencies and Remotion bundle are ready.\n'
