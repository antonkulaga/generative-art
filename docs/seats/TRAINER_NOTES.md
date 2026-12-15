# trainer — notes

State as of 2026-12-15T17:00Z (first seating; the sprint stops at 21:51Z, nothing new launched after 20:51Z).

## Where things are

- Working root outside the clone, on the large data disk: `genart/` beside the sources folder, with `ltx/` and
  `yume/` (vendor clone, environment, own test images each) and `logs/`. Job scripts take it as `GENART_ROOT` and
  the card as `GENART_CUDA`; neither is written into a tracked file.
- Weights go to the machine's model hub cache. Cached before the sprint: DINOv3 ViT-L/16 (and S, H+, 7B). SigLIP2
  base NaFlex: download started 16:54Z, log in `logs/siglip2-download.log`. The hub token on disk works.
- Devices at 16:56Z: all six 40 GB cards busy with other projects' jobs; five small-card nodes idle (20 cards of
  11 GB). So every first attempt goes to a small-card node; a 40 GB card only with a measured or documented reason
  (D3), and only when one is free.

## Decisions taken (D6: decide, record, report)

- Generator for RM3: LTX-Video 2B 0.9.8 distilled, the small checkpoint the brief names, by first and last frame
  conditioning. Rejected for the first attempt: the 13B checkpoints and Wan2.1 FLF2V-14B (larger; the brief says
  small first and no silent swap).
- World model for RM4: Yume-5B-720P by its single-image interface. A fallback is named only after two failed
  setup fixes.
- The baseline is a linear crossfade on frames padded, never cropped, to the generator's size.

## Open items

- `urgent` child: LTX environment, weights, `experiments/keyframe_transitions/ltx_pair.{py,sbatch}`. Then I submit
  the smoke job on a small-card node (`genart-ltx-smoke`).
- `urgent` child: Yume environment, weights, `experiments/yume_exploration/yume_single.sbatch`.
- `urgent` child: `src/generative_art/transitions/` baseline, sheets, CLI, tests. I read and commit by path.
- `waits on the lead`: the embedding extraction entry point; then `genart-embed` on a small card.
- `waits on the presenter`: three pairs (RM3), one work (RM4).
- `unattended`: tell the kit's seat-builder of the first seating (`first seating:` in `#agent-chat>seating`), with
  the commits and what became of each handoff item.
- `unattended`: send the rigger the facts found by trial (small-card nodes' driver, RAM, free cards).

## Budget used

Primary generation attempts 0 of 12; technical retries 0 of 4; fine-tuning minutes 0 of 30.

## State at 17:12Z (the session hit its usage limit here)

- LTX smoke 6882505 failed: the text encoder does not fit a second 11 GB card in fp16 (10.40 GiB allocated, out
  of memory). Technical retry 1 of 4 submitted as `genart-ltx-smoke`, text encoder on the CPU, one card, output
  `ltx/runs/smoke_2080_fp16_t5cpu`. NOT yet in `GPU_JOBS.jsonl`: add its line, and look at every frame before
  anything else. If it fails again: one 40 GB card, with this measured reason, when one is free.
- Yume is ready (`experiments/yume_exploration/`, untracked): documented minimum 16 GB, so it needs a 40 GB card;
  all six were busy at 16:56Z. Asked the neighbouring trainer in `#agent-chat>gpu` whether one frees by itself.
  The child estimates 128 GB of RAM (unmeasured). Smoke line: in the child's report, env `YUME_*` variables.
- Presenter's pairs and world-model work: message 650447860 (commit 6207f52). Pair 1 first:
  `open-apollinaire-la-colombe-poignardee` to `open-meiselman2-micrographic-menorah`.
- Presenter's 30-pass autoencoder run: taken; a child is writing `experiments/vae_passes/`; submit it on a small
  card when the child reports.
- Uncommitted, mine to read and commit by path: `experiments/keyframe_transitions/`, `experiments/yume_exploration/`,
  `experiments/GPU_JOBS.jsonl`; CLAUDE.md §4 and the changelog need their lines. Commit 09c676c (baseline) told to
  the lead.
- The seat's picture: drawing failed here; asked in `#agent-chat>avatars`.
- Budget: primary attempts 1 of 12 (failed), technical retries 1 of 4.
