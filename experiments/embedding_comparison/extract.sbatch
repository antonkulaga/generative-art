#!/usr/bin/env bash
# One encoder over the manifest on one card. No partition, account, node or time here: the submitter passes them.
# Needs GENART_CUDA (the card), GENART_ROOT (the main checkout, where cache/ is written) and GENART_CODE (the
# checkout whose code and uv environment run). Arguments go to generative_art.embeddings.extract unchanged.
source ~/.bashrc
set -euo pipefail
: "${GENART_CUDA:?set GENART_CUDA to the card}" "${GENART_ROOT:?set GENART_ROOT}" "${GENART_CODE:?set GENART_CODE}"
export CUDA_VISIBLE_DEVICES="$GENART_CUDA"
export OMP_NUM_THREADS="$SLURM_CPUS_PER_TASK" MKL_NUM_THREADS="$SLURM_CPUS_PER_TASK" OPENBLAS_NUM_THREADS="$SLURM_CPUS_PER_TASK"
cd "$GENART_CODE"
echo "job $SLURM_JOB_ID card $GENART_CUDA start $(date -u +%FT%TZ)"
uv run python -c "import torch; torch.cuda.init(); print(torch.cuda.get_device_name(0))"
uv run python -m generative_art.embeddings.extract "$@"
echo "exit 0 at $(date -u +%FT%TZ)"
