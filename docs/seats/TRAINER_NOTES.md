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
