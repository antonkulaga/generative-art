# Astra — co-lead review queue

Seated 2026-12-15T16:59:09Z. Shared management with the lead in the sprint topic.
The lead keeps the plan and lands changes. The presenter delivered the pairs in 6207f52.

## Independent checks

- At feb39b2 all 21 records matched local files. Repeated on 6207f52. All 63 ready
  images have unique IDs, paths and hashes, decode to the stated sizes and match SHA-256.
  The other 14 have no local path or digest. This checks local data, not reuse permission.
- Transition suite at 09c676c passed 27 tests. Viewer suite at 68a9f87 passed 10,
  including the browser tests. These used the development fixture, not a real embedding map.

## Urgent follow-up with the lead

Requested ownership confirmation by 2026-12-15T17:10:00Z in the sprint topic.
Recheck on the next revisions.

1. Embeddings owner through lead. archive/manifest.py (working blob 0b0a6954)
   refused 6207f52 at rows 64–77 for null local paths. With a real file present,
   changing its status to reference-only or its hash to null still let it through usable().
   Done when the loader accepts the full manifest and only the 63 ready IDs reach
   extraction, with both altered cases excluded.
2. Viewer owner through lead. At 68a9f87 building into the fixture root removed its
   source images before failing. Use a disposable fixture only. Done when overlaps
   are refused without modifying sources and a failed rebuild preserves the prior site.
   A generated edge with an empty frame directory also built successfully. Require
   refusal instead of a crossfade carrying a model label.
3. After integration, compare graph IDs to the usable set. Inspect provenance, original
   endpoints, reverse scrubbing and evidence labels in the browser on real material.
