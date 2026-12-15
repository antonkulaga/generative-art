# Agent Guidelines — generative-art

Experiments toward an image archive that visitors navigate through embeddings and generated transitions

`AGENTS.md` is a symlink to this file. If the two ever differ, that is a bug —
`ln -sf CLAUDE.md AGENTS.md`.

---

## Read these first, in this order

Obligatory. Read them yourself. **Do not delegate a document you are about to judge a design
against**: a subagent returns a summary, and a summary of a rule drops the qualifier the decision
turned on. Delegation is for finding things, never for deciding them.

1. **docs/ROADMAP.md** — open work only, in order.
2. **docs/CHANGELOG.md** — what actually landed, newest first.
3. **docs/DECISIONS.md** — the calls settled with the maintainer, each with the alternative it
   rejected.

A charter, when the repository keeps one (a format or a schema, whose invariants outrank any plan),
goes first in this list and wins any conflict with a plan. A per-area reference is listed in §8, read
when the task touches its area.

Everything below is self-contained: no rule here requires following a link to know what you must
not do. Links carry positive detail only.

**The `.claude/` layer is part of this repository's contract.** Its skills, agents, commands and
hooks are named here, each with a line saying what it is for, or they are found by accident. Where
a skill is the canonical copy of a procedure, this file says so in one line and does not restate it.
None existed when this file was written.

Sessions that take a standing role (a seat) all load this file; each seat's own priming lives under
`docs/seats/`, and the seats kit runs them.

---

## 1. When rules conflict: ask, never infer

When two rules conflict (this file against a sibling repository's, against the person's global
preferences, a rule against what the code does), stop and ask. Do not pick the one that looks
better, do not synthesise a compromise, do not silently follow the more specific file. A conflict
between two live rules is almost always a real difference in what the repositories are, and
inferring which applies here is the guess that produces a rule nobody agreed to.

1. **Survey first, ask second.** Read both rules whole and find out why each side holds its
   version. A question that does not carry the reason cannot be answered.
2. **One question per conflict, batched**, never dripped. Each gets two to four concrete options.
3. **Each option states its cost**: what breaks, what it forces elsewhere, which rule it
   contradicts.
4. **Recommend one, and say so.**
5. **Record the answer where it will be read again**: the rule into its section below, the reason
   into §9 in the maintainer's own words, the call into `docs/DECISIONS.md` with the alternative it
   rejected. An answer not written down gets asked again.

A conflict with the charter is not a question: the charter wins.

**Adopting this file is such a moment.** It was laid by the seats kit's `bin/init.py`, and the
sections marked "Not yet written" have more than one right answer. The questions to ask before the
first change: the build, run and test commands; the layout beyond `docs/`; the dependency tier the
code may carry; whether consumers report to this repository (then it keeps a consumer inbox,
which the kit's triage role runs) and which repositories it consumes; whether a `git pull` into it
can break a user's install (then a STOP banner goes at the very top of this file, with the
sentence to hand the person); the sibling repositories, read-only unless the task targets them.

---

## 2. Non-negotiables

Read the whole list before the first edit. The reason follows each rule, because a rule without its
reason gets argued away at 2 a.m.

- **Never claim a test would have caught a bug without running it against the buggy code** and
  watching it fail. A new test is checked by breaking the code it guards.
- **Never silently fall back when the primary input is missing.** Refuse, or say loudly what was
  substituted: the person cannot see that the source differs.
- **Never fill a value from the same source that checks it.** The check then compares a source with
  itself and agrees perfectly, and the value moves from honestly unverified to apparently verified.
  A lookup reports, the person decides, the check checks; a refusal a tool prints is kept verbatim.
- **Never collapse unknown into yes or no.** A check that could not run is not a check that passed;
  a timeout is not a negative answer. Unknown is said as unknown.
- **Never read a reproducible result as a correct one.** A digest match, a strict mode, a
  reproducible build say the bytes came out the same, not that they mean what was intended.
- **Never commit a placeholder path or a made-up example value.** It proves nothing and outlives
  the session that invented it.
- **Never commit archival media, model weights or a credential.** Viewing or downloading a work is no permission
  to republish it, and this repository is public: an original, a frame of one, or a generated clip conditioned on
  one is committed only on the person's word for that item. The manifest carries links and rights, never media.
- **Never present what did not run as a result.** Every image, clip and caption carries one of four labels:
  archival source, prototype capture, model output, concept visualization. A process that exited 0 is not a
  successful demonstration until its artifact was looked at.
- **Never attribute a judgement to the artistic collaborator** that she did not give: an agent's artistic reading
  is provisional and said as the agent's.
- **Never commit large data.** Anything over about 5 MB that must travel goes through Git LFS; a
  large blob in history is very hard to remove afterwards.
- **Never track `.leak_words` or `.leak_allow`.** They name everything the leak gate protects
  (copy `.leak_words.template` to `.leak_words` and fill it; the kit's `bin/leak-gate.sh install`
  turns the gate on). Never commit with `--no-verify`.
- **Git: commit as you go**, one coherent block per commit: a behaviour with its test, doc and
  changelog line. No conventional-commit prefixes. Stage explicit paths, never `git add -A` or
  `git add .`: they sweep in secrets, editor swap files and junk. Local branches are free to create
  and switch. No push, tags, releases, branch deletion or history rewriting: those are the
  maintainer's, unless a seat's priming grants one in writing, by name. Never `git stash drop` or
  `git stash clear`, even on request.

---

## 3. Layout

```
docs/                 all tracked markdown except this file and README.md
docs/seats/           each seat's job description (priming) and notes
configs/              encoder and transition settings, one file per configuration that ran
src/generative_art/   archive (manifests), embeddings, navigation (graph, map, viewer), transitions, correspondence, axes, demo
experiments/          job scripts, RUNS.jsonl (one record per attempt, failures too), GPU_JOBS.jsonl
data/MANIFEST.jsonl   the image manifest: ids, sources, rights and permission status; no media
data/media/           ignored: archival originals and frames, never committed
cache/                ignored: embeddings and intermediate assets
outputs/              ignored: clips, screenshots, contact sheets, proposal drafts, the review pack
```

`outputs/` stays on disk and out of git (DECISIONS D4): it holds generated media derived from archival works whose
reuse is not cleared, and proposal drafts that name people. Its markdown is working material, exempt from §6's
naming rule. `HANDOFF.md` and `AUTONOMOUS_LOOPS.md`, where the clone has them at its root, are the person's two
briefs, untracked on purpose: read them, never commit them.

---

## 4. Build, run, test

No code existed when this file was written. Python, managed by `uv`: `uv sync`, `uv run pytest`,
`uv run python -m generative_art...`; never `uv pip install`, never the system Python. The seat that adds an entry
point lists it here, with what it does, in the same commit. Every entry point is listed here with what it does.

- `uv run python -m generative_art.transitions crossfade A B --out-dir D --num-frames N --fps F --height H --width W`:
  the labelled baseline passage between two images, padded and never cropped; frames, `clip.mp4` and `run.json`.
- `uv run python -m generative_art.transitions sheet CLIP_OR_FRAMEDIR --out sheet.png --count 8 --label "..."`: a
  contact sheet of evenly spaced frames, first and last included; the label opens with one of the four evidence labels.
- `uv run python -m generative_art.transitions compare --baseline DIR --generated DIR --out sheet.png`: the baseline
  above a generated clip at the same positions, each row labelled.
- `experiments/keyframe_transitions/ltx_pair.sbatch` (runs `ltx_pair.py`): one LTX-Video 2B 0.9.8 distilled passage
  from image A at the first frame to image B at the last, padded never cropped; frames, `clip.mp4`, `run.json`. Needs
  `GENART_ROOT` (the working folder with the model's environment) and `GENART_CUDA`. On an 11 GB card: `--dtype bf16
  --vae-dtype bf16 --text-encoder-device cpu --offload model`, at most 320x512 by 49 frames (the decoder in fp16 is
  broken: 4 dB after one pass).
- `experiments/vae_passes/vae_passes.sbatch` (runs `vae_passes.py`): one image encoded and decoded by the LTX video
  autoencoder N times in a row, chosen passes saved with per-pass PSNR in `run.json`.
- `experiments/yume_exploration/yume_single.sbatch` (runs `yume_single.py`): one Yume-5B exploration clip from one
  image and a `MOVE:ROTATION;...` action sequence, by the vendor's single-GPU interface. On 11 GB cards: four cards of
  one node with `YUME_EXTRA="--vae-memory-opt --dit-cards 1,2,3 --pad"` (blocks split over cards 1-3; `--pad`
  letterboxes the input, since the vendor's loader stretches any image to 16:9). About 6 min a segment at 30 steps.
- `GENART_ROOT=... uv run python experiments/runs_ledger.py`: rebuilds `experiments/RUNS.jsonl` from every run's
  `run.json`, one record per attempt, failures included; what was seen in a run comes from `experiments/INSPECTED.json`.
- `experiments/tts/narrate.sbatch` (runs `narrate.py`): English narration with Qwen3-TTS 1.7B CustomVoice, a stock
  voice, from the pitch scripts' Spoken line column or from `--text-dir DIR` (`<concept>.txt`); WAVs with duration,
  pause and clipping checks in `run.json`. Needs `GENART_ROOT` and `GENART_CUDA`; fits one 11 GB card in fp32.
- `experiments/multi_image_scene/one_scene.sbatch` (runs `one_scene.py`): several images given to MapAnything (Apache-2.0)
  as views of one scene; the point cloud, a camera per image, `views.png`, `flight.mp4`. Fits one 11 GB card (5.5 GB).
  `one_scene.py --redraw DIR` draws again from the saved points, no GPU. The model's loader cuts edges to one size.
- `experiments/embedding_comparison/extract.sbatch`: `generative_art.embeddings.extract` on one card, from the
  checkout named by `GENART_CODE`, writing under `GENART_ROOT`.
- `uv run python -m generative_art.archive.engineering_set`: downloads two public-domain-labelled newsreels and
  writes an engineering test set of frames with its own manifest under `cache/engineering/`.
- `uv run python -m generative_art.embeddings.extract --manifest M --encoder configs/encoders/X.toml --device cpu|cuda`:
  frozen embeddings of the manifest's ready records into `cache/embeddings/`, keyed by image hash, model revision and
  preprocessing; nothing cached is recomputed. Reference-only records are never processed.
- `uv run python -m generative_art.navigation.build --manifest M --out cache/navigation/graph.json [--curator-edges F] [--k 3]`:
  the graph the viewer reads: nearest neighbours per encoder and for the mixture, a fixed-seed display projection,
  curator links kept apart. Refuses while an encoder's vectors are missing.
- `uv run python -m generative_art.navigation.build attach --graph G --a ID --b ID --kind computed|generated --frames-dir DIR --label TEXT [--model M --run-id R]`:
  adds a prepared passage to a pair's links; a rebuild of the graph carries attached passages over.
- `uv run python -m generative_art.navigation.viewer build --graph G --out DIR`, `... serve --dir DIR --port N`,
  `... capture --dir DIR --out DIR2`: the static map and transition player, served on the local interface, and its
  screenshots and scrub frames. The build refuses an output that overlaps its sources and a generated passage
  without its frames.
- `uv run python -m generative_art.correspondence.run --a A --b B --out DIR --frames 49`: a passage warped along
  matched patches of the frozen visual encoder, labelled as not generated; frames, a clip, the match picture, a
  contact sheet against the crossfade and `run.json`.
- `uv run python -m generative_art.axes.run --manifest M --out outputs/axes/axes.json`: agreement between the encoders
  (mutual neighbours, linear CKA), axes defined by pairs of text prompts in SigLIP 2's shared space with a strip per
  axis, and a date regression tested with whole films held out; written to `axes.json`.
- `uv run python -m generative_art.demo build --config configs/demo.toml --out outputs/demo`, `... capture --out DIR`: the demo
  and review pack from one pick-list of ideas and labelled pieces; refuses with every problem listed (a missing path, an
  unknown evidence label, an empty idea, an output overlapping a source); copies the pieces and the viewer site, writes
  `index.html` and `README.txt`; capture takes full-page and per-section screenshots. The original pick-list format
  accepts one interactive site. With `version = 2` each site has its own `link_text` and gets its own directory in
  the order listed (`site/`, `site-2/`, and so on). The private selection expects the prepared Elsewhere site and
  recording under `outputs/astra-review/compass/`. The main manifest contains all nine sources. Playback of the walk
  requires WebGL 2.
- `GENART_ROOT` names the checkout whose `data/media/`, `cache/` and `outputs/` are used; a worktree sets it.
- `uv run python -m generative_art.demo copies --runs "$GENART_VAE_RUNS" --out outputs/review/copies` builds
  the offline What the Model Forgets study before the main demo. Use a fresh output directory.
  `GENART_VAE_RUNS` names the parent of the three full-resolution run folders. Setting it also enables
  the browser and input checks on those private runs in `tests/test_demo_copies.py`.
- `RUN_SLOW=1 uv run pytest -m slow`: the tests that load real model weights.

**Run the commands yourself** rather than telling the person to run them, except where a command
needs an interactive terminal: then hand over the exact line.

---

## 5. Code and tests

- **A result that can be unknown says so.** Yes, no and unknown are three answers; when "no" has
  kinds (a refusal, a timeout, a crash, a malformed input), the answer carries which.
- **Ordering is load-bearing** wherever bytes are hashed, compared or shipped: never emit in the
  order of a set or a map without a stable sort.
- **Aggregate a warning raised in a loop**: by reason, once, with a count.
- **Timestamps are stored as ISO-8601 UTC** and shown in local time.
- **A deprecation warning in code you touched is a blocker**: the API moved; fix it, and the rule
  here, so the pattern does not return.
- **Internals are free to change; the contract is not.** The public API, the shape of what is
  written or sent and the command line change only on purpose, and with a version.
- **Tests run the real code path on real data** and compute the expected values from the fixture
  at run time. Never mock the transformation under test. Assert relationships (set equality, sums,
  round trips) over existence or counts, and cover the edges: empty, null, a boundary, malformed
  input.

---

## 6. Docs and their lifecycle

- **All markdown goes in `docs/`**, except this file and `README.md`. Every file under `docs/` is
  named in UPPER_SNAKE; directories stay lowercase.
- **`docs/` is the ground truth.** This file repeats from it only what orients a reader, and every
  prohibition lives here in full: a "don't" behind a link does not get read.
- **`docs/ROADMAP.md` holds open work only.** Done items leave it; the changelog says what landed.
- **`docs/CHANGELOG.md`** records what landed, newest first, in the same commit as the change,
  including a change made here to follow a repository this one consumes.
- **Update the affected docs in the same commit as the change**, never after.
- **Something that belongs to a repository this one consumes but does not own** is reported to
  that repository's inbox (its issues, or its consumer inbox), restated in its terms, never filed
  into its roadmap, and its repository is never edited or committed to. Our side of it goes into our
  changelog.
- **Before a pull request**, show `git diff <upstream>/main --stat HEAD` and
  `git log <upstream>/main..HEAD --oneline` and wait for approval. Files of one installation (local
  settings, local configs) stay out.
- **Prose is plain and honest.** Never describe a capability the repository does not have.

---

## 7. Self-correction

When outdated knowledge of an API causes a real failure, fix the code and the rule here (and the
affected `docs/`), so the next session does not repeat it. When the maintainer corrects a
preference, it goes into §9 in their words, with the reason.

## 8. References

What to read when the work needs it. Keep the rules a session must not break in the sections above, not only here.
One line each: the path, relative to this file, what it is for, and after `tags:` the roles or duties of the seats
kit's duty catalogue, `every` (every seat) or `subagent` (every subagent of a seat's session). The seats kit shows a
seat's session each reference tagged for it whole, at its start, and a subagent each tagged `subagent`; an untagged
one is only listed here. Keep the heading as it is: the kit finds the list by it.

- `docs/ROADMAP.md`: open work only, in order.
- `docs/CHANGELOG.md`: what landed, newest first.
- `docs/DECISIONS.md`: the calls settled with the maintainer, each with the alternative it rejected.
- `docs/SPRINT_STATE.md`: the sprint's clock, owners, active jobs and next actions. tags: every
- `docs/seats/README.md`: which seat owns what.

## 9. Learned

Append-only, one line each: the maintainer's preferences in their own words, and the facts of this
machine and this project that reading the code does not reveal.

- 2026-12-15, the maintainer: "you shold try to paralelzie aas much as psosible and use chil opus 5.5 agents for
  work as we have olimtied time when you reprot results you should attach screenshots and you should also
  cherry-pick best stuff for the demo" (DECISIONS D5).
- This machine's cluster rules (devices, partitions, proxy, caches) are in the person's global instructions and the
  organisation's rigger's inventory, never in this repository: it is public, and names no host.
- 2026-12-15, the maintainer on recovering a limited session, "Organizations can be switched" and
  "What metters is credits, not organization". Check all usage windows before switching (DECISIONS D14).
