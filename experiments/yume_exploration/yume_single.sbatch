#!/bin/bash
# One Yume-5B-720P exploration clip: one image, one prompt, one short action sequence.
# Partition, account, node, time, cpus, mem and --comment are given on the sbatch command line.
#
# Required environment (set in the calling shell, then sbatch --export=ALL):
#   GENART_CUDA     the card index, or a list like 0,1,2,3 for a split run (SLURM does not set CUDA_VISIBLE_DEVICES here)
#   GENART_ROOT     working root; expects $GENART_ROOT/yume/{vendor,env}
#   YUME_IMAGE      one input image
#   YUME_PROMPT     scene text (appended after the camera sentence the demo builds)
#   YUME_ACTIONS    MOVE:ROTATION per segment, separated by ; or , e.g. 'W:·;W:·;None:←'
#   (sbatch --export splits on commas: set these in the environment and pass --export=ALL)
#   YUME_OUT        output directory (clips, run.json, demo log)
# Optional: YUME_SEED (default 42), YUME_STEPS (50), YUME_FRAME_ZERO (32),
#   YUME_RESOLUTION (704x1280 | 544x960), YUME_EXTRA (extra flags, e.g. --memory-opt)
#SBATCH --job-name=genart-yume
#SBATCH --ntasks=1
#SBATCH --output=yume-%j.out

# ~/.bashrc (proxy, HF_HOME, uv) is not written for `set -u`: source it before turning strict mode on.
source ~/.bashrc
set -euo pipefail

missing=()
for v in GENART_CUDA GENART_ROOT YUME_IMAGE YUME_PROMPT YUME_ACTIONS YUME_OUT; do
  [[ -n "${!v:-}" ]] || missing+=("$v")
done
if (( ${#missing[@]} )); then
  echo "yume_single.sbatch: REFUSING TO START, unset: ${missing[*]}" >&2
  exit 2
fi

export CUDA_VISIBLE_DEVICES="$GENART_CUDA"
export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:-1}" MKL_NUM_THREADS="${SLURM_CPUS_PER_TASK:-1}" \
       OPENBLAS_NUM_THREADS="${SLURM_CPUS_PER_TASK:-1}" POLARS_MAX_THREADS="${SLURM_CPUS_PER_TASK:-1}"
export TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1
export PYTORCH_CUDA_ALLOC_CONF="${PYTORCH_CUDA_ALLOC_CONF:-expandable_segments:True}"
export TRITON_CACHE_DIR="${TMPDIR:-/tmp}/triton-$SLURM_JOB_ID"

ENV_DIR="$GENART_ROOT/yume/env"
VENDOR="$GENART_ROOT/yume/vendor"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# sbatch copies the script to a spool directory; find the wrapper from the submit directory then.
WRAPPER="$HERE/yume_single.py"
[[ -f "$WRAPPER" ]] || WRAPPER="${SLURM_SUBMIT_DIR:-.}/experiments/yume_exploration/yume_single.py"
[[ -f "$WRAPPER" ]] || { echo "yume_single.sbatch: cannot find yume_single.py" >&2; exit 2; }

mkdir -p "$YUME_OUT"
echo "start $(date -u +%FT%TZ) host=$(hostname) cuda=$CUDA_VISIBLE_DEVICES cpus=${SLURM_CPUS_PER_TASK:-?}"
nvidia-smi --query-gpu=index,name,memory.used,memory.total --format=csv,noheader || true

# GPU memory sampling across the whole job (the wrapper also records torch's own peak).
nvidia-smi --query-gpu=timestamp,index,memory.used --format=csv,noheader -i "$GENART_CUDA" -l 5 \
  > "$YUME_OUT/nvidia_smi_memory.csv" 2>/dev/null &
SMI_PID=$!
trap 'kill $SMI_PID 2>/dev/null || true' EXIT

# shellcheck disable=SC2086
uv run --project "$ENV_DIR" --frozen --no-sync python "$WRAPPER" \
  --vendor "$VENDOR" \
  --image "$YUME_IMAGE" \
  --prompt "$YUME_PROMPT" \
  --actions "$YUME_ACTIONS" \
  --out-dir "$YUME_OUT" \
  --seed "${YUME_SEED:-42}" \
  --steps "${YUME_STEPS:-50}" \
  --frame-zero "${YUME_FRAME_ZERO:-32}" \
  --resolution "${YUME_RESOLUTION:-704x1280}" \
  ${YUME_EXTRA:-}

echo "end $(date -u +%FT%TZ)"
