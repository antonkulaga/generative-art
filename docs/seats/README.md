# Seats

The standing jobs this repository runs with the seats kit (DECISIONS D1, D8, D9). Each is one session with a job
description here and a notes file beside it.

| Seat | Role | Owns | Pushes |
|---|---|---|---|
| [lead](LEAD.md) | lead | `docs/ROADMAP.md`, `docs/SPRINT_STATE.md`, `src/generative_art/` (archive, embeddings, navigation), `configs/encoders/`, the demo | `main`, by fast-forward |
| [astra](ASTRA.md) | Codex co-lead and reviewer | acting lead and plan owner when Claude is unavailable, dependencies, blocker follow-up, independent reviews and `ASTRA_NOTES.md` | nothing, the lead lands |
| [trainer](TRAINER.md) | trainer | `experiments/`, `src/generative_art/transitions/`, `configs/transitions/`, the device queue | nothing; the lead lands |
| [presenter](PRESENTER.md) | presenter | `data/MANIFEST.jsonl`, `docs/ARCHIVE_SHORTLIST.md`, `outputs/<concept>/` (visuals and proposals), `outputs/review/` | nothing; the lead lands |

Every seat hands independent pieces of its work to child agents on Opus 5.5, attaches screenshots to each report of
a result, and keeps the four evidence labels of `CLAUDE.md` §2 (D5).
