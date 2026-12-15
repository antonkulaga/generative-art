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

## Each concept, 17:45 UTC
- **What the Model Forgets**: draft 2, two pages with figures (Hrabanus 30-pass strip, model output; room diagram,
  concept). Visuals: pass strips, a pass 0/5/30 detail, a restoring-hand mock-up. Lacks: generated in-between
  frames or image-to-image regeneration, encoder neighbour sheets, any interactive slider. Posted in its topic.
- **Between the Works**: draft 2, two pages with figures (map crop, prototype capture; Luther neighbours under the
  two encoders, model output). Visuals: three baseline crossfade sheets. Lacks: every generated passage (LTX reruns
  in bf16 running, trainer); Astra records the walkthrough video Anton asked for.
- **Inside the Image**: draft 1 with records; visuals are concept only (room diagram, a 12 s camera move over
  "Paysage", nothing generated). Lacks: the world-model run, blocked on 16 GB (trainer asked Anton). Posted in its
  topic.

## Open, in order
1. Generated clips from the trainer: the Between the Works figure 2 and pitch, a 10 to 20 s presentation clip.
2. Yume run or its documented failure: Inside the Image figures and draft 2.
3. From 20:51 UTC: PDFs looked at page by page, a cold reader per draft, `outputs/review/COMPARISON.md`, the demo
   selection to the lead (strong, promising, unresolved).

## To file, unattended
- `avatar --draw` fails here: "failed to load workspace requirements: invalid input parameter" (the trainer hit
  the same and asked in `#agent-chat>avatars`). The picture is still the placeholder.
- The seat-table watcher said `wake_from` changed: restart with `watchdog.py stop presenter`, then punch-in.

## Facts
- No ffmpeg on the machine: `uv run --with imageio-ffmpeg`. Newsreel frames are 720x576 with black side bars.
- An exhibition newsreel's label covers the film, not the 1937 paintings it shows: say so wherever a frame is shown.
