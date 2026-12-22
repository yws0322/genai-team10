#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
root="${PM_MODEL_ROOT:-$PWD/.models}"
repo="${WAN_REPO:-$root/Wan2.2}"
weights="${WAN_WEIGHTS:-$root/Wan2.2-TI2V-5B}"
mkdir -p "$root"
if [ ! -f "$repo/wan/textimage2video.py" ]; then
  mkdir -p "$repo"
  revision="${WAN_REVISION:-main}"
  curl --retry 2 -fsSL "https://codeload.github.com/Wan-Video/Wan2.2/tar.gz/$revision" | tar -xz --strip-components=1 -C "$repo"
fi
if [ ! -x .wan-venv/bin/pip ]; then
  python3 -m venv .wan-venv || {
    mkdir -p .tools
    python3 -m venv --without-pip .wan-venv
    curl -fsSL https://bootstrap.pypa.io/get-pip.py -o .tools/get-pip.py
    .wan-venv/bin/python .tools/get-pip.py
  }
fi
py="$PWD/.wan-venv/bin/python"
"$py" -m pip install packaging ninja wheel setuptools huggingface_hub
"$py" -m pip install --index-url "${WAN_TORCH_INDEX:-https://download.pytorch.org/whl/cu128}" "${WAN_TORCH_WHEEL:-torch==2.8.0}" 'torchvision==0.23.0' 'torchaudio==2.8.0'
filtered=$(mktemp)
trap 'rm -f "$filtered"' EXIT
awk '!/^flash_attn/' "$repo/requirements.txt" > "$filtered"
"$py" -m pip install -r "$filtered"
# FlashAttention requires a compatible CUDA compiler or a local wheel.
if [ -n "${WAN_FLASH_WHEEL:-}" ]; then
  "$py" -m pip install "$WAN_FLASH_WHEEL"
else
  "$py" -m pip install --no-build-isolation 'flash-attn==2.8.3'
fi
if [ "${WAN_SKIP_WEIGHTS:-0}" != 1 ] && { [ ! -f "$weights/models_t5_umt5-xxl-enc-bf16.pth" ] || [ ! -f "$weights/Wan2.2_VAE.pth" ]; }; then
  "$py" -c 'import os,sys; from huggingface_hub import snapshot_download; snapshot_download("Wan-AI/Wan2.2-TI2V-5B",local_dir=sys.argv[1],revision=os.getenv("WAN_WEIGHTS_REVISION"))' "$weights"
fi
printf '\nWAN_REPO=%s\nWAN_WEIGHTS=%s\nWAN_PYTHON=%s\n' "$repo" "$weights" "$py"
