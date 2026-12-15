# presenter — notes

State as of 2026-12-15 17:00 UTC (sprint 16:51 to 21:51 UTC; packaging only from 20:51).

## Done
- Seated; hello sent to the secretary; watchers desk, brief, automode armed and alive.
- `data/MANIFEST.jsonl`: 21 ready-to-process records (commit feb39b2, local, the lead lands). Lead and trainer told.
- First drafts of the three concepts, by children, every capability still marked pending:
  `outputs/between-the-works/`, `outputs/inside-the-image/`, `outputs/what-the-model-forgets/`
  (proposal, ai-statement, pitch-script, evidence-and-limitations, brief each).

## Open, in order
1. Three scouting children write `outputs/review/manifest_parts/{nisv,poex,open}.jsonl` and notes, due 17:25 UTC:
   merge into the manifest (validate keys, sha256, sizes), write `docs/ARCHIVE_SHORTLIST.md` (about 12 records,
   ready apart from reference-only, one rationale and one uncertainty each), choose three pairs (similar form,
   related concept, curatorial leap) and one world-model work, send to trainer and lead by 17:35 UTC.
   Provisional world-model start already offered: `nisv-a6f87d32-t0011`.
2. PO.EX works are reference-only (permission required): the permission request is a desk question with a default
   (go on with public-domain material); the child drafts the request text, nobody sends it.
3. Fill the record slots of the three drafts from the shortlist; then visuals (RM5) from the first working viewer
   and the trainer's clips, each with one of the four evidence labels, in `outputs/<concept>/visuals/captions.md`.
4. Last hour: three PDFs rendered and every page looked at, a cold reader per draft, `outputs/review/COMPARISON.md`,
   the demo selection to the lead with reasons (strong, promising, unresolved).
5. First-seating report to `@agents-kit/builder` in `#agent-chat>seating`, opening `first seating:`.

## To file, unattended
- `avatar --draw` fails here: "failed to load workspace requirements: invalid input parameter" (the trainer hit
  the same and asked in `#agent-chat>avatars`). The picture is still the placeholder.
- The seat-table watcher said `wake_from` changed: restart with `watchdog.py stop presenter`, then punch-in.

## Facts
- No ffmpeg on the machine: `uv run --with imageio-ffmpeg`. Newsreel frames are 720x576 with black side bars.
- An exhibition newsreel's label covers the film, not the 1937 paintings it shows: say so wherever a frame is shown.
