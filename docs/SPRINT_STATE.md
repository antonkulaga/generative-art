# Sprint state

The five-hour sprint's clock and owners. The lead keeps it true; every seat reads it at each start.

- `started_at`: `2026-12-15T16:51:16+00:00` (17:51 local, +01:00).
- `stop_at`: `2026-12-15T21:51:16+00:00` (22:51 local). From `2026-12-15T20:51:16+00:00` (21:51 local): nothing new
  launched, only inspection and packaging.

| Item | Owner | State | Next |
|---|---|---|---|
| RM1 shortlist and pairs | presenter | done (6207f52): 77 records, 63 ready, three pairs, the world-model work | |
| RM2 map and viewer | lead | done on main (5f21ef7): 63 works, 403 links, three passage kinds, true crossfade; site `outputs/viewer/real` | Astra records the walkthrough for the maintainer |
| RM3 transitions | trainer | done for the three pairs: pair 1 at seed 43 is the good one, pairs 2 and 3 failures, all in the viewer | |
| RM4 world model | trainer | Yume-5B needs 16 GB: a two-card split on 11 GB cards meanwhile; one 40 GB card under D3 if one frees without displacing a job | first single-image run |
| RM5 visuals | presenter | building: What the Model Forgets visuals from the 30-pass run | each idea's visuals in its topic (D10) |
| RM6 proposals | presenter | three drafts, two pages each before figures | figures from the results |
| RM9 correspondence warp | lead | done: attached in the viewer as a computed passage | more text pairs if time allows |
| RM10 encoder balance | lead | done: continuous slider, standardised mixture (9656c99) | |
| RM11 JEPA and concept axes | lead | done (3767fac): I-JEPA third encoder, two working text axes, the date axis failed | |
| RM12 world to world | trainer | after RM4's first run | |
| RM8 demo and pack | lead | generator merged (f8d142d), first pick of 21 pieces in `configs/demo.toml`, page `outputs/demo/index.html` | final cut from 20:51 UTC |

Active jobs: the trainer's, listed in `experiments/GPU_JOBS.jsonl`. Devices held by the lead: none.
Chat: one topic per idea in the repository's channel (D10); `sprint` for coordination.
