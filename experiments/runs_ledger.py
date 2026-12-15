"""Rebuild experiments/RUNS.jsonl from the run.json files under $GENART_ROOT, one record per attempt, failures too.

What a person saw in a run is not in its run.json; it lives in experiments/INSPECTED.json (run id -> text), which
this script reads and never writes. A run with no entry there says "not looked at". Machine paths are written as
$GENART_ROOT / $HF_HOME or repository-relative, since the repository is public.

    GENART_ROOT=... uv run python experiments/runs_ledger.py
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FAMILIES = [  # (experiment, glob under GENART_ROOT, run id prefix)
    ("keyframe_transitions", "ltx/runs/*/run.json", "ltx-"),
    ("vae_passes", "vae_passes/*/run.json", "vae-"),
    ("yume_exploration", "yume/runs/*/run.json", "yume-"),
    ("multi_image_scene", "mapanything/runs/*/run.json", "scene-"),
]
NARRATION = [  # narration runs write one run.json per output folder
    ("tts", "outputs/narration/run.json", "tts-pitch-scripts"),
    ("tts", "outputs/astra-review/narration/run.json", "tts-voiceovers"),
]


def scrub(text: str, root: str) -> str:
    text = text.replace(str(REPO) + "/", "").replace(root, "$GENART_ROOT")
    hf = os.environ.get("HF_HOME")
    if hf:
        text = text.replace(hf, "$HF_HOME")
    return re.sub(r"/home/[A-Za-z0-9_.-]+/", "~/", text)


def main() -> int:
    root = os.environ.get("GENART_ROOT")
    if not root:
        print("REFUSED: set GENART_ROOT", file=sys.stderr)
        return 2
    inspected_path = REPO / "experiments" / "INSPECTED.json"
    inspected = json.loads(inspected_path.read_text()) if inspected_path.is_file() else {}
    records = []
    for experiment, pattern, prefix in FAMILIES:
        for f in sorted(Path(root).glob(pattern), key=lambda p: (p.stat().st_mtime, str(p))):
            run_id = prefix + f.parent.name
            run = json.loads(f.read_text())
            status = str(run.get("status", ""))
            default = "failed: no output to look at" if status.startswith(("failed", "refused")) else "not looked at"
            records.append({"run_id": run_id, "experiment": experiment, "run": run,
                            "inspected": inspected.get(run_id, default)})
    for experiment, rel, run_id in NARRATION:
        f = REPO / rel
        if f.is_file():
            records.append({"run_id": run_id, "experiment": experiment, "run": json.loads(f.read_text()),
                            "inspected": inspected.get(run_id, "not listened to")})
    lines = [scrub(json.dumps(r, sort_keys=True, default=str), root) for r in records]
    (REPO / "experiments" / "RUNS.jsonl").write_text("".join(line + "\n" for line in lines))
    unseen = sum(1 for r in records if r["inspected"].startswith("not "))
    print(f"{len(records)} runs written; {unseen} not looked at or listened to")
    return 0


if __name__ == "__main__":
    sys.exit(main())
