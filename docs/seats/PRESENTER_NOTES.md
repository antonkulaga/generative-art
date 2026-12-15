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

## Each concept, 17:50 UTC
- **What the Model Forgets**: draft 3, two pages (Hrabanus 30-pass strip; room diagram). Evidence: autoencoder
  passes, encoder drift (`visuals/encoder_drift/`: DINOv3 keeps the source first, SigLIP 2 re-files it), a
  restoring-hand mock-up. Challenge now A2 then B2 (Astra's review). Lacks: generated in-between frames on purpose,
  the map movement, the slider.
- **Between the Works**: draft 3, two pages (map crop; pair 1 storyboard). One generated passage works (pair 1);
  pairs 2 and 3 cut (trainer reruns them). `visuals/pair1_presentation.mp4` (14 s). Astra made a 31 s walkthrough
  over the warp and narration scripts in `outputs/astra-review/`; the trainer makes the speech audio.
- **Inside the Image**: draft 1; concept only (room diagram, 12 s camera move over "Paysage"). Ten rich works added
  for the world model (d242d3e): Hunters in the Snow first. Yume waits on a 40 GB card freed by the genomics seats.

## Open, in order
1. Yume output or its failure: Inside the Image draft 2, storyboard, figures.
2. Cold readers on the three drafts; fix contradictions, list the rest for the person.
3. From 20:51 UTC: PDFs looked at page by page, `outputs/review/COMPARISON.md`, the demo selection to the lead.

## To file, unattended
- `avatar --draw` fails here: "failed to load workspace requirements: invalid input parameter" (the trainer hit
  the same and asked in `#agent-chat>avatars`). The picture is still the placeholder.
- The seat-table watcher said `wake_from` changed: restart with `watchdog.py stop presenter`, then punch-in.

## Facts
- No ffmpeg on the machine: `uv run --with imageio-ffmpeg`. Newsreel frames are 720x576 with black side bars.
- An exhibition newsreel's label covers the film, not the 1937 paintings it shows: say so wherever a frame is shown.
