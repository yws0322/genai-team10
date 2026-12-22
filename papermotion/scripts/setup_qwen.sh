#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
root="${PM_MODEL_ROOT:-$PWD/.models}"
weights="${QWEN_PATH:-$root/Qwen3-VL-8B-Instruct}"
if [ ! -x .qwen-venv/bin/pip ]; then
  python3 -m venv .qwen-venv || {
    mkdir -p .tools
    python3 -m venv --without-pip .qwen-venv
    curl -fsSL https://bootstrap.pypa.io/get-pip.py -o .tools/get-pip.py
    .qwen-venv/bin/python .tools/get-pip.py
  }
fi
py="$PWD/.qwen-venv/bin/python"
"$py" -m pip install --index-url "${WAN_TORCH_INDEX:-https://download.pytorch.org/whl/cu128}" 'torch==2.8.0' 'torchvision==0.23.0'
"$py" -m pip install 'transformers==4.57.6' 'accelerate>=1.11,<2' 'huggingface_hub>=0.34,<1' Pillow
if [ ! -f "$weights/config.json" ]; then
  "$py" -c 'import os,sys; from huggingface_hub import snapshot_download; snapshot_download("Qwen/Qwen3-VL-8B-Instruct",local_dir=sys.argv[1],revision=os.getenv("QWEN_WEIGHTS_REVISION"))' "$weights"
fi
printf '\nQWEN_PATH=%s\nQWEN_PYTHON=%s\n' "$weights" "$py"
