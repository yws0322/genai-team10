#!/usr/bin/env bash
#SBATCH --job-name=papermotion
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=02:00:00
set -euo pipefail
cd "${SLURM_SUBMIT_DIR}"
export PM_GPU_ASSIGNED=1
trap 'bash scripts/stop.sh' EXIT
trap 'exit 143' TERM INT
bash scripts/start.sh
echo "Node: $(hostname). Forward its local frontend port via SSH."
while sleep 10; do
  kill -0 "$(cat storage/logs/backend.pid)"
  kill -0 "$(cat storage/logs/frontend.pid)"
done
