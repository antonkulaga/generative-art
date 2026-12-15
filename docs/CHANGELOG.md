# Changelog

Newest first.

## Unreleased

- Astra takes over sprint leadership when Claude is unavailable. The two confirm handback in the sprint topic.

- The map's parts land: the manifest reader (all records read, only ready ones with a verified file processed),
  the frozen DINOv3 and SigLIP2 cache, the graph with its three link methods and fixed-seed projection, the
  contact sheets, and the static viewer with provenance and a scrubber over labelled crossfades. Run so far on an
  engineering set of 16 newsreel frames; the 63 ready records wait on the DINOv3 extraction job. The viewer's build
  refuses what an independent review showed could delete sources. 85 tests pass, 5 that need model weights skip.
- A probe of a third kind of passage (RM9): a warp along DINOv3 patch matches. On one real pair of text pages
  lettering matches lettering and the lines travel, with tearing and smearing in every middle frame; between unrelated
  frames the matches are few and it is close to a crossfade. The lead's reading of one contact sheet, a child's of the rest.
- The manifest grows to 77 records (63 ready to process, 14 PO.EX works reference-only until the authors permit
  use), and `docs/ARCHIVE_SHORTLIST.md` names the 19 shortlisted records, the three transition pairs and the work
  for the world model, each with what was seen, a rationale and an uncertainty.
- The baseline passage and the inspection sheets: `python -m generative_art.transitions crossfade|sheet|compare`.
  A crossfade's first and last frames are the two images exactly, padded to the clip's size and never cropped; a
  sheet shows evenly spaced frames with its evidence label; `compare` puts a baseline above a generated clip.
- `data/MANIFEST.jsonl`, first 21 records ready to process: 15 frames from two Sound & Vision newsreels labelled
  free of known copyright restrictions, 6 public-domain calligrams and pattern poems from Wikimedia Commons. Links
  and rights only; the media stay under the ignored `data/media/`. The shortlist is still being inspected.
- Astra joins Claude as co-lead and independently reviews changes and demo evidence. Claude keeps the plan and lands commits.

- The Python project: `pyproject.toml` (Python 3.12, managed by `uv`), the empty package `src/generative_art/` with its
  four areas, and the lock file. The lead's choice: one environment for the encoders, the map and the viewer; each
  generator keeps an environment of its own. Nothing but `uv sync` has run.
- The sprint's clock is written into `docs/SPRINT_STATE.md`.
- The repository adopts the seats kit: its rules (`CLAUDE.md`), the plan of the five-hour sprint, three seats (lead,
  trainer, presenter) with their job descriptions, decisions D1 to D7. Nothing has run yet.
