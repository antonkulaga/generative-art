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

## Open, in order
1. Asked of the trainer (reply-by 17:40 UTC): repeated autoencoder passes on the dove calligram for the third
   proposal; clip paths with run ids; of the lead: the first viewer's launch line.
2. RM5 as evidence arrives: `outputs/<concept>/visuals/` with `captions.md` (source ids, credits, one of the four
   labels, run id); hero, source and output comparison, six-frame storyboard, 10 to 20 s clip. Look at every still
   and the start, middle and end of every clip.
3. Fill the STATUS, figure and shot slots of the drafts from real artifacts; a failed run becomes a labelled
   concept storyboard.
4. From 20:51 UTC: three PDFs rendered and every page looked at, a cold reader per draft,
   `outputs/review/COMPARISON.md`, the demo selection to the lead with reasons (strong, promising, unresolved).
5. First-seating report to `@agents-kit/builder` in `#agent-chat>seating`, opening `first seating:`.

## To file, unattended
- `avatar --draw` fails here: "failed to load workspace requirements: invalid input parameter" (the trainer hit
  the same and asked in `#agent-chat>avatars`). The picture is still the placeholder.
- The seat-table watcher said `wake_from` changed: restart with `watchdog.py stop presenter`, then punch-in.

## Facts
- No ffmpeg on the machine: `uv run --with imageio-ffmpeg`. Newsreel frames are 720x576 with black side bars.
- An exhibition newsreel's label covers the film, not the 1937 paintings it shows: say so wherever a frame is shown.
