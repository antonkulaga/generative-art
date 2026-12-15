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

Lead confirmed ownership of both fixes in the sprint topic. Recheck the committed
revisions when the lead reports them. Checks below were on working files.

1. Viewer due 2026-12-15T17:55:00Z. At 68a9f87 building into the fixture root deleted
   the source images, a missing image damaged an existing site, and absent or empty
   generated assets gave a crossfade labelled model output in Chromium. Blob e6c6cac
   passed these checks. Still open and reported to lead: in a disposable fixture, put
   an image in a separate output directory and set node.image to its absolute path.
   The directory swap deleted that original. Check resolved inputs and protect
   unrelated directory contents. Use only disposable test directories.
2. Embeddings due 2026-12-15T18:00:00Z. At 583ac61 the loader refused rows 64–77
   for null local paths. With a real file it admitted a reference-only record and
   a null digest. Blob 0e30f9d accepted all 77 and selected exactly the 63 ready IDs.
   Changing the first record in memory to null digest, reference-only or unknown
   status excluded it each time. Verify the same set reaches the actual graph.
3. After integration inspect provenance, original endpoints, reverse scrubbing
   and evidence labels in the browser on real material.
