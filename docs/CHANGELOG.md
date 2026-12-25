# Changelog

Newest first.

## Unreleased

- The roadmap's last item, unrelated paintings given to a multi-view world model, is closed as done in 992ed11: its
  scripts, run records and inspection notes were already committed, and its result is the entry below. The lead's
  roadmap check of 2026-12-25 found it still marked as being built.
- The lead's seat now watches this repository's GitHub issues: no seat here holds the issues duty by its role, so the
  lead acts for it. No issue had been filed as of 2026-12-23.
- Several images as one scene (after the sprint, on the maintainer's word): MapAnything given three unrelated paintings,
  with three frames of one generated walk as the control. The control comes back as one place; the paintings are merged
  too, the campanile of San Marco standing behind Delft. WorldMirror 2.0 was not run: its licence excludes the EU.
- A private [MapAnything](https://huggingface.co/facebook/map-anything-apache) comparison shows the three
  unrelated paintings breaking apart as the camera moves. At a 5% depth tolerance, 0.1% of visible pixel
  comparisons matched, against 38.6% for three frames of the winter walk. The screenshot and 12-second
  scored film are in the Inside the Image topic. The result describes only those two examples.
- Three editable worksheets and draft PDFs with AI statements are in `outputs/review/application`.
  The worksheets follow the public call. The login screen prevented comparison with the submission form.

- The private review pack is complete. Extract `outputs/review/art-review.zip` and open `art-review/START.md`
  or `art-review/demo/index.html`. The selection includes three interactive sites, eight gallery films and
  the revised one-minute edit, the three proposal sets and a record of the checks and failed attempts.
  All 574 file digests matched after extraction and playback was checked separately in Chromium.

- The private one-minute edit ends with the generated walk beside the winter painting and a turn in Elsewhere.
  The gallery and results index leave out both arch studies. Elsewhere identifies the cropped archival views at
  rest and the programmed passage in motion. All nine checksums match the expanded main manifest.

- Ten walkable public-domain paintings and prints join the manifest (97 records, 83 ready) as world-model
  starting images, after the first page-based picks stayed flat.
- The final scheduler check covers 41 project jobs plus five probes, all ended. The run ledger includes the Babel
  and Piranesi walks. In the latter the white margins disappear as the camera approaches the stairs. The cross on
  the Hrabanus page vanishes in the small study, while both strokes remain in the larger interactive sequence.
  The gallery caption and private drafts now distinguish the two runs.

- Inside the Image now opens with Elsewhere, a steerable browser study of nine paintings, and an 18-second
  recording. It replaces the fixed three-painting loop in the private selection. The generated films still have
  fixed paths. The working walk, recording and credits stay outside git under D4.
- The private review drafts include three two-page PDFs, their editable sources, statements of AI use, one-minute
  pitches, limitations and a comparison. The Inside the Image draft shows the actual browser passage separately
  from the proposed room and generated viewpoints. All six pages were inspected.

- A one-minute screening edit brings the five studies together with an original score. The portable preview includes
  the revised pitches, limits and proposal text. A fresh extraction played both interactive sites with relative paths.

- The private review now includes a still, a source comparison, a six-frame storyboard, a short film and credits
  for each of the five ideas. The map walkthrough uses 73 images and shows a generated passage forward and
  a computed warp backward. The Second Arch joins the winter and tower walks in a loop with two programmed
  moves through traced openings. The two attempts to generate the joins still cut. No new device jobs.

- What the Model Forgets now opens as a second offline experience in the demo. Visitors can choose among three
  works, scrub through 30 recorded copies of each and reveal the archival input with touch, a pointer or the
  keyboard. The builder checks source eligibility, input hashes, fitted pixels at zero and the full set of PNGs.
  The new 20-second recording shows the working gesture. The earlier film still contains the original mock-up.

- Demo pick-lists can opt into version 2 to include multiple interactive sites with separate links and directories.
  The first map still opens from `site/index.html`. Existing pick-lists keep the single-site limit.

- The private demo opens with the interactive map and presents seven films with sound across five ideas (D12).
  Three walks pairs archival sources with generated video. The separate loop through painted arches is scripted.
  Small screens now fit the media and keep linked headings clear of the menu. A Chromium test covers both.

- The private demo explains which steps run in code and which use model weights. Its map has 73 images and 472 stored links.
  The pick-list uses the Exhibition preview from build/exhibition, two scripted concept visualizations (a sphere and a
  loop through three painted arches), and a film about repeated autoencoder passes. All media stays in ignored outputs.
- The shortlist, three endpoint trials, first real world-model walks, warp and encoder balance have left the open plan.
  The two world-to-world joins cut between images. The separate nested loop demonstrates a scripted route.

- The date axis: a range such as 1910-1915 is no longer read as 1910, and Spearman's rho gives tied years their average
  rank (59 dates hold 19 distinct years). Both found by the co-lead's review; each test fails on the old code. The
  axis still fails as before.
- The demo pick-list carries the narrated walkthrough and the ten seconds on the generated passage.
- A prepared passage records the work its frames start from (`start`), and the viewer plays it from there. Both portrait
  passages had played backwards: edges store their ends sorted, and the viewer reversed by that order (an independent
  review found it; the new browser test fails on the old logic).
- The demo and review pack: `configs/demo.toml` lists the ideas and the pieces picked for each, every piece with one of
  the four evidence labels; `python -m generative_art.demo build` writes `outputs/demo/index.html` with the viewer site
  beside it. A first pick of 21 pieces over the five ideas, each looked at; the final cut is an edit of that file.
- RM11 done, without training: I-JEPA ViT-H/14 is a third encoder (aspect kept, no crop); the three encoders agree
  well above chance on the 63 works (mutual 5-neighbour overlap 0.43 to 0.54, chance 0.08; linear CKA 0.78 to 0.88),
  much of it likely frames of one film being neighbours. Text-prompt axes in SigLIP 2's space work for "letters
  arranged into a picture" and "sculpture or painting"; "handwriting or photograph" and "old or crisp" measure the
  same thing (r 0.81). A date axis fitted from the embeddings is worse than guessing the median year when whole films
  are held out (MAE 81 years against 63): it fails, and is marked so. No fine-tune: nothing it would fix showed up.
- The viewer carries the trainer's three generated passages (LTX-Video 2B 0.9.8 distilled) beside the crossfade and
  the warp: the calligram to the menorah at seed 43, and the two other pairs as the failures they are (a hard cut, a
  cut through white).
- Narration for the demo videos: Qwen3-TTS 1.7B CustomVoice (Apache-2.0, a stock voice, no cloning) on one 11 GB
  card, from the pitch scripts or plain text files, each WAV checked for length, pauses and clipping.
- Ten rich public-domain paintings, prints and manuscript pages join the manifest (87 records, 73 ready) as
  starting images for the world model, on the maintainer's word; the shortlist ranks them.
- The correspondence warp is attached as a computed passage to the presenter's two other pairs as well. Between the
  portrait drawn in writing and a painted portrait filmed in 1937, 130 patches match and the oval frame travels into
  the painted one; between the carved head and the spiral snail, 17 match and it is close to a crossfade (the lead's
  reading of the contact sheets). `navigation.build attach` now takes only `frame_*` files by default: with `*`, a
  run folder's contact sheet sorted before the frames and became a passage's first frame.
- The plan: the map and viewer (RM2), the correspondence warp (RM9) and the encoder balance (RM10) are done and leave
  the roadmap; RM11 (JEPA and concept axes) is added on the maintainer's question.
- Generated passages run on an 11 GB card: LTX-Video 2B 0.9.8 distilled from a first and a last image, with the
  decoder in bf16 (its fp16 decode is broken, measured). Also the repeated-autoencoder probe for What the Model
  Forgets, the Yume world-model job (it needs a 16 GB card), the embedding job, and `experiments/GPU_JOBS.jsonl`.
- The viewer: every thumbnail can be clicked in every layout (positions nudged apart for display only, links
  untouched); an edge carries passages of three kinds, crossfade, computed and generated, switchable on one pair,
  and `navigation.build attach` adds one, carried over a rebuild (the correspondence warp is attached to the
  calligram and menorah pair); a balance slider between DINOv3 and SigLIP 2 recomputes each work's links in the
  browser under a standardised mixture; the crossfade is a true blend, its midpoint the mean of its ends (an
  independent review measured the old one darkening). 93 tests pass, 5 that need model weights skip.
- Each idea has its own topic in the repository's channel, opened with its description (D10).
- Astra takes over sprint leadership when Claude is unavailable. The two confirm handback in the sprint topic.

- The map's parts land: the manifest reader (all records read, only ready ones with a verified file processed),
  the frozen DINOv3 and SigLIP2 cache, the graph with its three link methods and fixed-seed projection, the
  contact sheets, and the static viewer with provenance and a scrubber over labelled crossfades. Run so far on an
  engineering set of 16 newsreel frames; the 63 ready records wait on the DINOv3 extraction job. The viewer's build
  refuses what an independent review showed could delete sources. 85 tests pass, 5 that need model weights skip.
- A probe of a third kind of passage (RM9): a warp along DINOv3 patch matches. On one real pair of text pages
  lettering matches lettering and the lines travel, with tearing and smearing in every middle frame; between unrelated
  frames the matches are few and it is close to a crossfade. The lead's reading of one contact sheet, a child's of the rest.
- The manifest grows to 77 records (63 ready to process, 14 PO.EX works reference-only until the authors permit
  use), and `docs/ARCHIVE_SHORTLIST.md` names the 19 shortlisted records, the three transition pairs and the work
  for the world model, each with what was seen, a rationale and an uncertainty.
- The baseline passage and the inspection sheets: `python -m generative_art.transitions crossfade|sheet|compare`.
  A crossfade's first and last frames are the two images exactly, padded to the clip's size and never cropped; a
  sheet shows evenly spaced frames with its evidence label; `compare` puts a baseline above a generated clip.
- `data/MANIFEST.jsonl`, first 21 records ready to process: 15 frames from two Sound & Vision newsreels labelled
  free of known copyright restrictions, 6 public-domain calligrams and pattern poems from Wikimedia Commons. Links
  and rights only; the media stay under the ignored `data/media/`. The shortlist is still being inspected.
- Astra joins Claude as co-lead and independently reviews changes and demo evidence. Claude keeps the plan and lands commits.

- The Python project: `pyproject.toml` (Python 3.12, managed by `uv`), the empty package `src/generative_art/` with its
  four areas, and the lock file. The lead's choice: one environment for the encoders, the map and the viewer; each
  generator keeps an environment of its own. Nothing but `uv sync` has run.
- The sprint's clock is written into `docs/SPRINT_STATE.md`.
- The repository adopts the seats kit: its rules (`CLAUDE.md`), the plan of the five-hour sprint, three seats (lead,
  trainer, presenter) with their job descriptions, decisions D1 to D7. Nothing has run yet.
