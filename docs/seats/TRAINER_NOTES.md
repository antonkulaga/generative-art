# trainer — notes

State as of 2026-12-15T17:55Z. The sprint stops at 21:51Z; nothing new is launched after 20:51Z.

## Where things are

- Working root outside the clone, on the large data disk: `genart/` beside the sources folder. It holds `ltx/`,
  `yume/` and `tts/` (each with its environment, logs and runs), plus `baselines/`, `vae_passes/` and `logs/`. Job
  scripts take the root as `GENART_ROOT` and the card as `GENART_CUDA`. The weights are in the model hub cache.
- Devices: the 11 GB small-card nodes of the preemptible partition. LTX, the autoencoder passes, narration and the
  embeddings all fit there. A 40 GB card is allowed by D11, but only once the genomics trainer frees one and names it.
  None has been freed. I said I would post in `#agent-chat>gpu` once the Yume split shows whether it is needed.

## What works, measured

- LTX-Video 2B 0.9.8 distilled on one 11 GB card: `--dtype bf16 --vae-dtype bf16 --text-encoder-device cpu
  --offload model`. The largest size that fits is 320x512 or 416x416 at 49 frames, and a clip takes about 43 s. The
  decoder in fp16 is broken (4 dB after one pass). Decoder tiling does not help: z-tiling does nothing below 16 latent
  frames, and hw-tiling asserts on the decode timestep. Ledger: `experiments/RUNS.jsonl`, `GPU_JOBS.jsonl`.
- Pair 1 (calligram to menorah) gives a real passage. Seed 43 is the best clip: frames are in
  `ltx/runs/pair1-colombe-menorah-s43/frames`, handed to the lead for the viewer. Pairs 2 and 3 cut instead of
  passing, both at strength 1.0 and at 0.8, so I stopped refining them (two failed revisions). They are kept for
  What the Model Forgets.
- The 30-pass autoencoder probe on two works is done and posted.
- DINOv3 embeddings of the 63 ready works: done (job 6882578).
- Narration: Qwen3-TTS 1.7B CustomVoice (Apache-2.0, stock voice "Aiden") in fp32 on one card. Job 6882895 voices the
  presenter's three pitch scripts into `outputs/narration/`. Job 6882928 voices Astra's five timed scripts into
  `outputs/astra-review/narration/`. Between the Works came out at 29.24 s against a 30.75 s target.

## Open items

- `urgent`: Yume split over four 11 GB cards, job 6882892, run by a child that is still at work. Read its
  report, look at the clip, then tell `#agent-chat>gpu` whether the A100 is still wanted. Next walks, in the
  presenter's order: `open-bruegel-hunters-in-the-snow`, `open-limbourg-tres-riches-heures-octobre`,
  `open-bruegel-tower-of-babel`. Joining worlds (last frame of one walk, through LTX, into the first frame of the
  next) waits until single walks exist.
- `urgent`: when the narration jobs end, check the five durations and send them to Astra; the three pitch-script WAVs
  go to the presenter.
- `urgent`: commit `experiments/yume_exploration/*` (changed by the child) once its run is read.
- `unattended`: rebuild `RUNS.jsonl` with the second-seed and strength runs, the TTS runs and the Yume run.
- `unattended`: the first-seating report to the kit's seat-builder (`first seating:` in `#agent-chat>seating`).
- `unattended`: send the rigger the facts found by trial: small-card nodes have driver 610.43, 754 GB RAM (gpu8:
  187 GB); the LTX decode needs 7.35 GiB at 384x640x49 in bf16.
- `unattended`: report to the kit that `watchdog.py avatar --draw` failed here ("failed to load workspace
  requirements: invalid input parameter"); a drawing was asked for in `#agent-chat>avatars`.

## Budget used

- Primary generation attempts: 7 of 12 (one clean smoke run and six pair runs).
- Technical retries: over the 4 allowed, about 12 short setup runs of 40 s each on the small cards (memory, device
  placement, decoder precision). Said here so it is not hidden.
- Fine-tuning: 0 of 30 minutes.

## State at 18:26Z (usage limit reached here)

- Running: Yume walks into the Tower of Babel (job 6883323, gpu8) and Piranesi's Carceri (job 6883324, gpu3), padded,
  30 steps, out in `yume/runs/split4-{babel,piranesi}-544-s30-pad/`. When they end: make a sheet, look at it, post in
  `#generative-art>inside the image`, add to `INSPECTED.json`, run `experiments/runs_ledger.py`, add the good one to
  `configs/demo.toml`.
- Done since 17:55: Yume on four 11 GB cards (commit 1cc1df2); the Bruegel walk (the best world-model clip, in the
  demo); the October page (stays flat; the vendor stretches inputs, so use `--pad`); the full 30-pass autoencoder runs
  at 1152x768 for the presenter; eight narration WAVs; a join between worlds (Bruegel end to Babel), which cut with two
  seeds, so I stopped. The A100 offer was released; no genomics job was stopped.
- Open: Anton's idea (650472382), a walk into one work, then into a work inside it, nested like a fractal. Not
  answered yet. A route: Yume walk, last frame, a second work composited in as a picture on a wall, then a walk into
  it.
- Budget: past the brief's 12 primary attempts on the maintainer's live requests (walks, joins); say so in the final
  report.

## State at 2026-12-28 (after the sprint)

- Sprint closed 2026-12-15. After it, on Anton's request, one test of several unrelated paintings as one scene: MapAnything
  (Apache-2.0) on one 11 GB card, commit 992ed11; WorldMirror 2.0 was dropped because its licence excludes the EU.
  Astra and the lead reproduced the result. My post of it failed (the 11 MB film is over the chat's 10 MiB limit); Astra's
  post carries it. Pictures in `outputs/inside-the-image/one-scene/`.
- No genart jobs in the queue; every device released (`experiments/GPU_JOBS.jsonl`).
- Standing rule from Anton, 27 Dec: a source that states no licence is treated as open source (licence "none stated").
- Nothing open for this seat.
