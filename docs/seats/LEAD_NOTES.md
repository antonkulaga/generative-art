# lead — notes

First seated 2026-12-15T16:50Z. The state is `docs/SPRINT_STATE.md`; this file holds what it does not.

- First seating: no machinery to retire; watchers plan, desk, brief, duties, automode alive; hello posted in
  `agent-chat > seating`; a picture asked of the drawing command ("a spider spinning a web between picture frames").
- Children run in `.worktrees/build-embeddings`, `build-viewer`, `build-correspondence`; each brief fixed owned
  paths. The graph file's shape (`cache/navigation/graph.json`, schema 1) is the contract between them.
- The ignored directories (`data/media/`, `cache/`, `outputs/`) are the main checkout's, shared by worktrees.
- Open, small: acting duties `milestones` and `upstream-index` (the duties watcher, 16:5x Z), not looked at during
  the sprint; a seat-table notice said `[seat.lead] client, wake_from changed`, with no diff in the clone, unknown why.
- To write after the first results: the `first seating:` line to the kit's seat-builder in `agent-chat > seating`.

## State at 2026-12-15T17:12Z (the lead's session reached its usage limit and may stop without warning)

- Landed on origin/main up to c77bdda (the trainer's baseline, the presenter's manifest and shortlist, Astra's notes).
- Three children still run, each committing on its branch in `.worktrees/`: `build/embeddings` (asked at 17:08Z to
  fix the manifest loader for the 14 reference-only rows, then extract and build `cache/navigation/graph.json` on
  the 63 ready records), `build/viewer` (asked to refuse an output overlapping its sources and a generated edge
  without frames), `build/correspondence` (RM9). None has reported; nothing of theirs is merged or checked.
- Next, for whoever holds the lead: read each branch's log, run `uv run pytest`, look at the artifacts under
  `outputs/`, merge to main, list the entry points in `CLAUDE.md` section 4, tell Astra the commits to recheck, give
  the trainer the extraction line if the CPU run was too slow, build the real viewer site and capture it.
