"""Engineering test set: two NISV PeerTube films, a few de-duplicated frames each, and a manifest.

For engineering only (so the embedding and graph code can run before the presenter's manifest exists). The films
go to `<root>/data/media/engineering/`, frames to `<root>/data/media/engineering/frames/`, and the manifest to
`<root>/cache/engineering/MANIFEST.jsonl`. The licence label is the one the PeerTube API returns at download time,
recorded verbatim; `permission_status` is null (unknown) because nobody has cleared reuse.

Frame selection: candidates are sampled every `--step` seconds; a candidate is kept when its 16x16 greyscale
thumbnail differs from every kept frame by more than `--min-diff` (mean absolute difference, 0..255); then at most
`--per-film` frames are taken evenly across the kept ones. Black frames (mean < 12) are skipped.

    uv run python -m generative_art.archive.engineering_set --root /path/to/main/checkout
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

from generative_art.archive.manifest import FIELDS, file_facts, write_manifest
from generative_art.archive.paths import resolve_root

PEERTUBE = "https://peertube.beeldengeluid.nl"
FILMS = (
    "a6f87d32-df89-4b10-a4bd-0b4919323f4c",
    "09298247-bcb1-4cb1-8875-18ecda629565",
)


def fetch(url: str, dest: Path | None = None, tries: int = 2) -> bytes | None:
    last = None
    for _ in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                data = r.read()
            if dest is not None:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
            return data
        except Exception as e:  # noqa: BLE001 - reported verbatim below
            last = e
    print(f"download failed after {tries} tries: {url}: {last!r}", file=sys.stderr)
    return None


def video_duration(ffmpeg: str, path: Path) -> float:
    out = subprocess.run([ffmpeg, "-i", str(path)], capture_output=True, text=True).stderr
    for line in out.splitlines():
        if "Duration:" in line:
            h, m, s = line.split("Duration:")[1].split(",")[0].strip().split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    raise RuntimeError(f"no duration in ffmpeg output for {path}")


def grab(ffmpeg: str, video: Path, t: float, dest: Path) -> None:
    subprocess.run(
        [ffmpeg, "-y", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", str(dest)],
        check=True,
    )


def thumb(path: Path) -> np.ndarray:
    with Image.open(path) as im:
        return np.asarray(im.convert("L").resize((16, 16)), dtype=np.float32)


def pick_frames(ffmpeg: str, video: Path, outdir: Path, vid: str, step: float, min_diff: float, per_film: int) -> list[tuple[float, Path]]:
    dur = video_duration(ffmpeg, video)
    cand_dir = outdir / "candidates" / vid
    cand_dir.mkdir(parents=True, exist_ok=True)
    kept: list[tuple[float, Path, np.ndarray]] = []
    t = 1.0
    while t < dur - 0.5:
        p = cand_dir / f"{t:08.2f}.png"
        if not p.exists():
            grab(ffmpeg, video, t, p)
        if p.exists():
            th = thumb(p)
            if th.mean() >= 12 and all(np.abs(th - k[2]).mean() > min_diff for k in kept):
                kept.append((t, p, th))
        t += step
    if len(kept) > per_film:
        idx = np.linspace(0, len(kept) - 1, per_film).round().astype(int)
        kept = [kept[i] for i in sorted(set(idx.tolist()))]
    out = []
    for t, p, _ in kept:
        dest = outdir / f"{vid[:8]}_t{t:07.2f}.png"
        dest.write_bytes(p.read_bytes())
        out.append((t, dest))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=None)
    ap.add_argument("--per-film", type=int, default=8)
    ap.add_argument("--step", type=float, default=2.0)
    ap.add_argument("--min-diff", type=float, default=18.0)
    args = ap.parse_args(argv)

    import imageio_ffmpeg

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    root = resolve_root(args.root)
    media = root / "data" / "media" / "engineering"
    frames_dir = media / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    records = []
    failed = []
    for vid in FILMS:
        meta_raw = fetch(f"{PEERTUBE}/api/v1/videos/{vid}")
        if meta_raw is None:
            failed.append(vid)
            continue
        meta = json.loads(meta_raw)
        (media / f"{vid}.api.json").write_bytes(meta_raw)
        video_url = f"{PEERTUBE}/download/web-videos/{vid}-576.mp4"
        video = media / f"{vid}-576.mp4"
        if not video.exists() and fetch(video_url, video) is None:
            failed.append(vid)
            continue
        licence = (meta.get("licence") or {}).get("label")
        date = meta.get("originallyPublishedAt")
        for t, frame in pick_frames(ffmpeg, video, frames_dir, vid, args.step, args.min_diff, args.per_film):
            facts = file_facts(frame)
            rec = {k: None for k in FIELDS}
            rec.update(
                id=f"eng-{vid[:8]}-t{t:07.2f}",
                title=meta.get("name"),
                creator=None,
                date_or_version=date[:10] if date else None,
                archive="Netherlands Institute for Sound & Vision (PeerTube)",
                record_url=meta.get("url"),
                media_url=video_url,
                local_path=str(frame.relative_to(root)),
                rights_label=licence,
                rights_url=None,
                permission_status=None,
                required_credit=None,
                parent_video_id=vid,
                timestamp_seconds=round(t, 2),
                notes="engineering test set; frame extracted with ffmpeg; licence label as returned by the PeerTube API",
                **facts,
            )
            records.append(rec)
    out = root / "cache" / "engineering" / "MANIFEST.jsonl"
    write_manifest(records, out)
    print(f"wrote {len(records)} records to {out}")
    if failed:
        print(f"FAILED films (no frames): {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
