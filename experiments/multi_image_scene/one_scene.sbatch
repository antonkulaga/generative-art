#!/usr/bin/env bash
# Several images as one scene, on one card. No partition, account, node or time here: the submitter passes them.
# Needs GENART_CUDA and GENART_ROOT (with mapanything/env). Arguments go to one_scene.py; submit from the checkout.
source ~/.bashrc
set -euo pipefail
: "${GENART_CUDA:?set GENART_CUDA to the card}" "${GENART_ROOT:?set GENART_ROOT}"
export CUDA_VISIBLE_DEVICES="$GENART_CUDA" HF_HUB_OFFLINE=1 TORCH_HOME="$GENART_ROOT/mapanything/torch"
export OMP_NUM_THREADS="$SLURM_CPUS_PER_TASK" MKL_NUM_THREADS="$SLURM_CPUS_PER_TASK" OPENBLAS_NUM_THREADS="$SLURM_CPUS_PER_TASK"
uv run --project "$GENART_ROOT/mapanything/env" --no-sync python experiments/multi_image_scene/one_scene.py "$@"
