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

## State at 21:17 UTC (sprint ends 21:51 UTC; Astra owns packaging and the final PDFs since the usage limits)
- Films done and looked at shot by shot: `outputs/between-the-works/film/`, `outputs/what-the-model-forgets/film/`
  (each with a chat copy under 10 MiB). Narration not yet listened to by a person.
- Inside the Image rests on the Bruegel walk (`visuals/bruegel_source_walk.png`); ten walkable works added by the
  last scout are in `outputs/review/manifest_parts/walkable.jsonl`, NOT yet merged into `data/MANIFEST.jsonl`.
- Astra's revised PDFs are in `outputs/review/revisions/`; my read-only review (credits for CC BY-SA works, the
  Hrabanus resolution caveat, the open-source line Anton asked for) went to her at 21:15 UTC.
- Demo selection sent: Inside the Image strong, Between the Works strong passage / promising whole, Forgets
  promising, the stitched and nested worlds unresolved.

## Open
1. Walkable works merged (manifest at 97), for the lead to land.
2. Desk question 209 (PO.EX permission) still open, default: nothing sent.
3. Results-topic post 650448438 stays (no move command in the kit).

## Anton's steering, 2026-12-15
- "Do not waste ceedits on licensing bullshit checks I will do it on reset, I need to work on real stuff": spend no
  agent time on licence or credit audits; the review already sent stands for Anton to use.
- "Nested arch looked cheap [...] not 2026 level": the programmed arch joins are not demo material as they are.

## To file, unattended
- `avatar --draw` fails here: "failed to load workspace requirements: invalid input parameter" (the trainer hit
  the same and asked in `#agent-chat>avatars`). The picture is still the placeholder.
- The seat-table watcher said `wake_from` changed: restart with `watchdog.py stop presenter`, then punch-in.

## Facts
- No ffmpeg on the machine: `uv run --with imageio-ffmpeg`. Newsreel frames are 720x576 with black side bars.
- An exhibition newsreel's label covers the film, not the 1937 paintings it shows: say so wherever a frame is shown.
