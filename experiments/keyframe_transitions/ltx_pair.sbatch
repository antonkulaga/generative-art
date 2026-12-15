#!/bin/bash
#SBATCH --job-name=ga-ltx-pair
#SBATCH --ntasks=1
#SBATCH --output=%x-%j.out
# One LTX-Video keyframe transition (image A -> image B). Partition, account, node, CPUs, memory,
# time and --comment are given on the sbatch command line, never here: this repository is public.
#
# Required environment (export before sbatch, or pass with --export=ALL,...):
#   GENART_ROOT   directory holding ltx/env (the uv environment) and ltx/vendor (LTX-Video clone)
#   GENART_CUDA   the card(s) this job may use, e.g. 0 or 2,3 (becomes CUDA_VISIBLE_DEVICES)
# Arguments are passed through to ltx_pair.py, e.g.
#   sbatch ... ltx_pair.sbatch --image-a A.png --image-b B.png --out-dir OUT --prompt "..." --seed 1
source ~/.bashrc   # proxy, HF_HOME; before set -u, as ~/.bashrc may read unset variables
set -uo pipefail

if [[ -z "${GENART_ROOT:-}" ]]; then
    echo "REFUSED: GENART_ROOT is not set" >&2; exit 2
fi
if [[ -z "${GENART_CUDA:-}" ]]; then
    echo "REFUSED: GENART_CUDA is not set (the card(s) for this job, e.g. 0 or 2,3)" >&2; exit 2
fi
ENV_DIR="$GENART_ROOT/ltx/env"
if [[ ! -x "$ENV_DIR/.venv/bin/python" ]]; then
    echo "REFUSED: no environment at $ENV_DIR/.venv (run uv sync there)" >&2; exit 2
fi

export CUDA_VISIBLE_DEVICES="$GENART_CUDA"
THREADS="${SLURM_CPUS_PER_TASK:-1}"
export OMP_NUM_THREADS="$THREADS" MKL_NUM_THREADS="$THREADS" OPENBLAS_NUM_THREADS="$THREADS" POLARS_MAX_THREADS="$THREADS"
export PYTORCH_CUDA_ALLOC_CONF="${PYTORCH_CUDA_ALLOC_CONF:-expandable_segments:True}"
# Weights come from the local HF cache only; the script asks for local files and refuses on a miss.
export HF_HUB_OFFLINE=1

SCRIPT_DIR="${SLURM_SUBMIT_DIR:-$(pwd)}/experiments/keyframe_transitions"
if [[ -n "${GENART_SCRIPT:-}" ]]; then SCRIPT_DIR="$(dirname "$GENART_SCRIPT")"; fi
if [[ ! -f "$SCRIPT_DIR/ltx_pair.py" ]]; then
    echo "REFUSED: $SCRIPT_DIR/ltx_pair.py not found (submit from the repository root, or set GENART_SCRIPT)" >&2
    exit 2
fi

echo "job ${SLURM_JOB_ID:-none} on $(hostname -s) CUDA_VISIBLE_DEVICES=$CUDA_VISIBLE_DEVICES threads=$THREADS start $(date -u +%FT%TZ)"
uv run --project "$ENV_DIR" --no-sync python "$SCRIPT_DIR/ltx_pair.py" "$@"
status=$?
echo "exit $status at $(date -u +%FT%TZ)"
exit $status
