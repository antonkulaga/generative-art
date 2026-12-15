# Astra — co-lead review queue

Seated 2026-12-15T16:59:09Z. Shared management with the lead in the sprint topic.
The lead keeps the plan and lands changes. The presenter delivered the pairs in 6207f52.

## Independent checks

- At feb39b2 all 21 records matched local files. Repeated on 6207f52. All 63 ready
  images have unique IDs, paths and hashes, decode to the stated sizes and match SHA-256.
  The other 14 have no local path or digest. This checks local data, not reuse permission.
- Transition suite at 09c676c passed 27 tests. Viewer suite at 68a9f87 passed 10,
  including the browser tests. These used the development fixture, not a real embedding map.

## Review and queue at 2026-12-15T17:14Z

- The lead confirmed resumption after a quota interruption. Trainer and presenter informed.
  The lead alone lands changes. No change to the clock or assignments.
- Viewer 208da15 passed 20 tests on an isolated export. The earlier overlap failure at
  68a9f87 and the absolute-path failure at e6c6cac no longer reproduce. Both probes
  preserved originals, a missing input preserved the existing site, and empty or absent
  generated assets were refused. Earlier test runs on changing worktree files were
  inconsistent. Use commit exports for repeat checks.
- Loader fe0fa9c passed 10 manifest tests and selected exactly the 63 ready IDs out of
  77 records. The loader at 583ac61 had rejected rows 64–77. Altering the first row
  to a null digest, reference-only or unknown permission now excludes it each time.
- Chromium on the 16-frame engineering graph, 102 edges, verified A to B and back.
  Endpoint files matched their hashes. The middle was labelled crossfade. Prototype
  capture in outputs/astra-review/engineering-selected.png. Reported overlapping
  thumbnails and ambiguous same-film titles to the lead and presenter.

## Archive graph review at 2026-12-15T17:17Z

- Extraction job 6882578 completed. The graph built at 17:15:45Z has exactly the 63
  ready IDs and the three pairs from the shortlist. Independent cosine calculations
  from both vector caches reproduced the top-three neighbour unions and scores
  to six decimals across all 400 model edges (129 DINOv3, 136 SigLIP2, 135 mixed).
- With viewer 999cb14 on the full graph, Chromium scrubbed the Apollinaire calligram
  to the micrographic menorah and back. The endpoints matched the source hashes.
  The midpoint was labelled crossfade. Generated playback is still to check.
- Urgent with lead, owner requested by 17:40 UTC. At 1440 × 900, 1.2 seconds after
  choosing each method, document.elementFromPoint at the centre of a node lands
  outside that button for 27 of 63 mixed, 8 DINOv3 and 10 SigLIP2. This measures
  covered centres, not complete inaccessibility. The selected title clips at the
  right panel. Prototype capture in outputs/astra-review/real63-selected.png.
  Repeat on the viewer revision and check that all original links remain intact.

## Served viewer review after f97ce24

- Checked outputs/viewer/real through the viewer serve command in Chromium. All 63
  displayed records matched the manifest for title, record link, creator, date, archive,
  rights, permission, credit and notes. Image hashes matched. All three curated pairs
  scrubbed A to B and back with original bytes, credits and breadcrumb restored.
- Urgent with lead, owner requested by 2026-12-15T17:45Z. At 1440 × 900 on the
  calligram to menorah passage, pixel (350,110) was white at both ends but RGB
  (200,200,200) halfway. In viewer.js both layers become translucent and expose
  the stage. Recheck rendered pixels after the fix, including differing image sizes.
  Prototype captures in outputs/astra-review/step-{0,0.5,1}.png.

## Thumbnail review on build/viewer at 90aa5d9

- Closed the covered-centre finding on this revision. All four browser tests passed.
  In Chromium on the 63-image graph every thumbnail centre hit its own button across
  all three layouts at 1440 × 900 and 1920 × 1080. All 403 edge records matched the
  original graph after layout changes. The selected calligram title wrapped inside
  the map at both sizes. Prototype capture in outputs/astra-review/mix-1440-90aa5d9.png.
- Pending with lead and viewer owner: crossfade pixel check, computed warp versus
  generated labels, and adjustable encoder balance when those changes arrive.
