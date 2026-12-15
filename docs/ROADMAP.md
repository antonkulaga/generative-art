# Roadmap

Open work only, in order. Each item is a section `## RMn — name` with a line saying its state and its
owner. A done item leaves this file; `docs/CHANGELOG.md` says what landed.

The five-hour sprint of the maintainer's briefs (`HANDOFF.md`, `AUTONOMOUS_LOOPS.md`; DECISIONS D1 to D7). The
clock is in `docs/SPRINT_STATE.md`. All items are decided; none waits on the maintainer.

## RM1 — Archive shortlist, manifest and the three pairs (loop A)

**State:** urgent · **Owner:** presenter

About 12 inspected records with permission status, `data/MANIFEST.jsonl`, `docs/ARCHIVE_SHORTLIST.md`, three
transition pairs and one work for the world model. Everything else waits on it: done within 45 minutes.

## RM2 — Embeddings, encoder comparison, map and viewer with baseline transitions (loop B)

**State:** urgent · **Owner:** lead (code), trainer (extraction jobs)

Two frozen encoders and one mixture compared on nearest-neighbour contact sheets; a fixed-seed map; a runnable
viewer with node selection, provenance and a scrubber over labelled crossfades; a screenshot and a recording.

## RM3 — Endpoint-conditioned generated transitions (loop C)

**State:** urgent, after RM1's pairs · **Owner:** trainer

One keyframe-conditioned generator benchmarked on one cheap pair, then the three pairs; each clip beside its
baseline, with run metadata; the useful ones in the viewer.

## RM4 — One artwork explored with a world model (loop D)

**State:** urgent, after RM1's single work · **Owner:** trainer

One or two inspected clips, or a documented failed attempt with a labelled storyboard.

## RM5 — Proposal visuals for each idea (loop E)

**State:** urgent · **Owner:** presenter

Per idea: a hero image, a source and output comparison, a six-frame storyboard, a 10 to 20 second clip where a
prototype exists, captions with evidence labels.

## RM6 — Three proposal drafts and their comparison (loop F)

**State:** urgent · **Owner:** presenter

Between the Works, Inside the Image, What the Model Forgets: a two-page proposal, an AI statement, a pitch script
and a limitations note each; `outputs/review/COMPARISON.md`.

## RM7 — Further ideas explored in parallel (D5)

**State:** urgent · **Owner:** lead

Each new idea gets an item of its own, an owner and a bounded first probe; candidates from the brief: a static 3D
reinterpretation of one work, regional correspondence as a warp guide, a visitor-adjustable encoder balance.

## RM8 — The demo and the review pack

**State:** urgent, last hour · **Owner:** lead

One demo cut from the best pieces of every idea, a launch command, the review pack on disk, a final report to the
maintainer with screenshots attached, every device released.
