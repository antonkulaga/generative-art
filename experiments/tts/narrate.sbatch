#!/bin/bash
#SBATCH --job-name=genart-tts-narrate
#SBATCH --ntasks=1
#SBATCH --output=%x-%j.out
# English narration of the pitch scripts with an open text-to-speech model (Qwen3-TTS CustomVoice, stock voice).
# Partition, account, node, CPUs, memory and --comment are given on the sbatch command line, never here:
# this repository is public.
#
# Required environment (export before sbatch, or pass with --export=ALL,...):
#   GENART_ROOT   directory holding tts/env (the uv environment with qwen-tts)
#   GENART_CUDA   the card for this job, e.g. 0 (becomes CUDA_VISIBLE_DEVICES)
# Arguments are passed through to narrate.py, e.g.
#   sbatch ... experiments/tts/narrate.sbatch --repo /path/to/generative-art --concepts between-the-works
source ~/.bashrc   # proxy, HF_HOME; before set -u, as /etc/bashrc breaks under set -u
set -euo pipefail

if [[ -z "${GENART_ROOT:-}" ]]; then
    echo "REFUSED: GENART_ROOT is not set" >&2; exit 2
fi
if [[ -z "${GENART_CUDA:-}" ]]; then
    echo "REFUSED: GENART_CUDA is not set (the card for this job, e.g. 0)" >&2; exit 2
fi
ENV_DIR="$GENART_ROOT/tts/env"
if [[ ! -x "$ENV_DIR/.venv/bin/python" ]]; then
    echo "REFUSED: no environment at $ENV_DIR/.venv (run uv sync there)" >&2; exit 2
fi

export CUDA_VISIBLE_DEVICES="$GENART_CUDA"
THREADS="${SLURM_CPUS_PER_TASK:-1}"
export OMP_NUM_THREADS="$THREADS" MKL_NUM_THREADS="$THREADS" OPENBLAS_NUM_THREADS="$THREADS" POLARS_MAX_THREADS="$THREADS"
export PYTORCH_CUDA_ALLOC_CONF="${PYTORCH_CUDA_ALLOC_CONF:-expandable_segments:True}"
# Weights come from the local HF cache only.
export HF_HUB_OFFLINE=1

SCRIPT_DIR="${SLURM_SUBMIT_DIR:-$(pwd)}/experiments/tts"
if [[ -n "${GENART_SCRIPT:-}" ]]; then SCRIPT_DIR="$(dirname "$GENART_SCRIPT")"; fi
if [[ ! -f "$SCRIPT_DIR/narrate.py" ]]; then
    echo "REFUSED: $SCRIPT_DIR/narrate.py not found (submit from the repository root, or set GENART_SCRIPT)" >&2
    exit 2
fi

echo "job ${SLURM_JOB_ID:-none} CUDA_VISIBLE_DEVICES=$CUDA_VISIBLE_DEVICES threads=$THREADS start $(date -u +%FT%TZ)"
set +e
uv run --project "$ENV_DIR" --no-sync python "$SCRIPT_DIR/narrate.py" "$@"
status=$?
echo "exit $status at $(date -u +%FT%TZ)"
exit $status
