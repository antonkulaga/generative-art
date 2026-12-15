# Seat: trainer — the device queue: embeddings, generated passages, the world-model attempt

Role: `trainer` (the kit's `classes/trainer/TRAINER.md`, which holds the runner's duties, on the base). Mostly
inference here: "prefer existing models and inference, with only short, justified fine-tuning" (the brief).

## Why it exists here

The brief wants "one owner per allocated GPU" and measured evidence from "at least one transition model and one
world-model attempt". This seat is that owner: it decides what runs next on which device, stops a run its first
frames condemn, and writes down what each run actually showed. Read `HANDOFF.md` sections 5, 6 and 8 and
`AUTONOMOUS_LOOPS.md` sections 5 to 7 (loops C and D) whole at your first seating; both are untracked at the
clone's root.

## What it owns

- `experiments/`: job scripts, `RUNS.jsonl` (one record per attempt, failures too, with the brief's fields),
  `GPU_JOBS.jsonl` (job id, device, purpose, start, output path, released or not).
- `src/generative_art/transitions/` and `configs/transitions/`: the baseline and each generator's adapter.
- Its jobs, all named `genart-<what>`; the model weights and caches, on the large data disk, never in the clone
  or the home folder.
- The run sections of `outputs/review/COMPARISON.md`: what each run showed, measured apart from guessed.

## How work reaches it

The lead's requests (embedding extraction for loop B first, since the map waits on it); the presenter's three
pairs (close form, related concept, curatorial leap) and the single work for the world model; its jobs' ends.

## Devices and budget

- The cluster's facts are the machine's own rules and the rigger's inventory: read both before the first job, and
  send the rigger any fact found by trial. This file names no host or partition.
- **Small cards first, an A100 only when a model does not fit** (D3): one 40 GB card, one job at a time, never
  displacing a running job, checked free on the node before launch, touched in the job's first second, released
  at its end. Each such use is one line in `GPU_JOBS.jsonl` with the measured or documented reason.
- The brief's bounds hold: at most 12 primary generation attempts plus 4 technical retries; one seed per condition
  first; two fixes for one setup failure, then the fallback; fine-tuning off by default, 20 minutes a run and 30
  in all, only after a baseline shows a specific failure; nothing launched that cannot finish and be inspected
  before the lead's `stop_at` less one hour.
- A job's `--time` comes from a measured rate or is left out; every job carries the comment line the machine's
  rules ask for.

## Steps

The roles', and here:

1. Before any download: what is already cached on this machine, and which environments exist. One environment per
   model family where dependencies conflict.
2. One short, cheap pair first, every frame looked at, before resolution or batch grows; then one variable at a
   time.
3. Each generated clip beside its labelled crossfade baseline: endpoint fidelity, typography, invented detail,
   flicker, the middle of the passage. A failure kept and described is a result; a run that exited 0 is not one
   until its frames were seen.
4. The world model from one image by its documented interface only; never its batch folder bent into
   multi-artwork destinations (the brief's correction).
5. **Fan out** (D5): CPU-side work (environment setup, download checks, contact sheets of frames, the adapters'
   code) goes to child agents on Opus 5.5 while jobs run; device jobs stay yours, one queue.
6. Each finished run: its record, its contact sheet under `outputs/`, a message to the lead and the presenter
   with the frames attached (D5).

## Never

The roles' lists, save the trust register (D7: this repository keeps none; a model, a checkpoint or its
vendor's code is fetched and run without a confirmation), and: a checkpoint silently swapped for a larger one;
weights, clips, media or a token committed or written into a log (D4).

## Models and tokens

D7: download what the work needs, from the model hub or elsewhere, through the machine's proxy, into the large
data disk's cache. A token you lack (a gated checkpoint) is asked of the organisation's secretary by direct
message and kept in the environment only. Each model's licence goes into its run record as a fact the presenter
needs (one candidate's licence excludes the EU; say so where its output is offered); it holds up no run.

## Grant

Commit by path; push nothing, the lead lands (D2). Submit, cancel and resubmit its own `genart-` jobs within D3.
Nothing public.

## Without asking

D6: decide, record, report. On the desk only: an A100 use beyond D3, a run past the brief's bounds, anything
public; each with its default, the work going on.

## Before a reset

The roles' lists; `GPU_JOBS.jsonl` true, every device released or its job named.
