# presenter — notes

State as of 2026-12-15 17:00 UTC (sprint 16:51 to 21:51 UTC; packaging only from 20:51).

## Done
- Seated; hello sent to the secretary; watchers desk, brief, automode armed and alive; watchdog restarted on the
  changed seat table.
- RM1 done at 17:02 UTC: `data/MANIFEST.jsonl` (77 records: 63 ready, 14 PO.EX reference-only) and
  `docs/ARCHIVE_SHORTLIST.md` with the three pairs and the world-model work, commits feb39b2 and 6207f52 (local, the
  lead lands). Sent to trainer and lead in `#generative-art>sprint`; result with three contact sheets posted in
  `#generative-art>results`.
- Desk question 209: ask PO.EX for permission now or after the artist picks a concept; default nothing is sent.
  The draft letter is in `outputs/review/manifest_parts/poex_notes.md` section 5.
- Three concept drafts exist in `outputs/<concept>/` (proposal, ai-statement, pitch-script,
  evidence-and-limitations, brief); a second pass by the same children fills the record slots, due 17:25 UTC.
- Visuals so far (all looked at, captions written): `outputs/between-the-works/visuals/` three baseline crossfades
  with six-frame sheets (Prototype capture, not generated); `concept_room.png` in the other two concepts' `visuals/`
  (Concept visualization). The lead's early viewer captures are in `outputs/review/viewer/` and the encoder
  comparison in `outputs/review/embedding-comparison/`: both on a 16-frame engineering set, to be retaken once the
  viewer reads the 63 ready records (DINOv3 extraction over them ended 17:15 UTC).
- PDFs: `uv run --script outputs/review/render_pdf.py CONCEPT...` writes `proposal.pdf` and a PNG per page; all
  three drafts are two pages before figures, so figures need cuts.
- The account's weekly quota stood at 98 % at 17:09 UTC: a session may stop without warning; keep these notes current.

## Each concept, 18:30 UTC (Anton asked for a jury-grade look: films, layout, viewer)
- **Between the Works**: draft 4 (cold-read fixes), designed two-page PDF; film 60 s
  `outputs/between-the-works/film/` (posted, chat copy); exhibition-view mockup posted, the lead builds it as a
  toggle; re-shoot the map shots from it when it lands.
- **What the Model Forgets**: draft 4, designed PDF; full 31-pass sequences (dove, Hrabanus, October page) at
  the trainer's run folders `vae_passes/*_1152x768_all/` on the data disk; film being cut by a child (due 19:10 UTC).
- **Inside the Image**: the Bruegel walk works (hunter and dog turn photographic, valley stays painted): figure
  `visuals/bruegel_source_walk.png` posted; the October page stayed flat. Draft being rebuilt on the walk (child,
  18:50 UTC). Anton: sources must be walkable panoramas, not flat pages; a scout fetches them (18:45 UTC).
- Tools: designed layout `uv run --script outputs/review/layout/render_layout.py [--clean] [CONCEPT...]`; fonts
  (OFL) in `outputs/review/fonts/` (the machine has no serif); chat uploads are capped at 10 MiB.

## Open, in order
1. Walkable works to the trainer; the Inside the Image film from the walks.
2. Forgets film; Inside film; re-shoot map shots from the exhibition mode.
3. From 20:51 UTC: clean PDFs looked at, `outputs/review/COMPARISON.md`, the demo selection to the lead (demo.toml).

## To file, unattended
- `avatar --draw` fails here: "failed to load workspace requirements: invalid input parameter" (the trainer hit
  the same and asked in `#agent-chat>avatars`). The picture is still the placeholder.
- The seat-table watcher said `wake_from` changed: restart with `watchdog.py stop presenter`, then punch-in.

## Facts
- No ffmpeg on the machine: `uv run --with imageio-ffmpeg`. Newsreel frames are 720x576 with black side bars.
- An exhibition newsreel's label covers the film, not the 1937 paintings it shows: say so wherever a frame is shown.
