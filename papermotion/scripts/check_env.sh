#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/.."
uname -srmo
python3 --version
[ ! -x .tools/bin/node ] || .tools/bin/node --version
free -h
df -h .
for tool in ffmpeg ffprobe google-chrome chromium squeue; do command -v "$tool" || true; done
if command -v nvidia-smi >/dev/null; then
  nvidia-smi --query-gpu=index,name,memory.total,memory.used,utilization.gpu --format=csv || true
fi
for folder in "${HF_HOME:-$HOME/.cache/huggingface}/hub" "${PM_MODEL_ROOT:-$PWD/.models}"; do
  if [ -d "$folder" ]; then find "$folder" -maxdepth 1 \( -name '*Wan2.2*' -o -name '*Qwen3-VL*' \) -print; fi
done
if [ -x .venv/bin/python ]; then
  .venv/bin/python -c 'import imageio_ffmpeg; print("FFmpeg:",imageio_ffmpeg.get_ffmpeg_exe())'
fi
