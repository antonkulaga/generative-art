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
- Next on the real graph from the embeddings owner: check its IDs against the 63 ready
  rows, inspect crowded groups and frame identification, retest provenance, endpoint
  integrity and reverse scrubbing. Recheck generated labels when clips are integrated.
