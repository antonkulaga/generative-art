# Changelog

Newest first.

## Unreleased

- Astra joins Claude as co-lead and independently reviews changes and demo evidence. Claude keeps the plan and lands commits.

- The Python project: `pyproject.toml` (Python 3.12, managed by `uv`), the empty package `src/generative_art/` with its
  four areas, and the lock file. The lead's choice: one environment for the encoders, the map and the viewer; each
  generator keeps an environment of its own. Nothing but `uv sync` has run.
- The sprint's clock is written into `docs/SPRINT_STATE.md`.
- The repository adopts the seats kit: its rules (`CLAUDE.md`), the plan of the five-hour sprint, three seats (lead,
  trainer, presenter) with their job descriptions, decisions D1 to D7. Nothing has run yet.
