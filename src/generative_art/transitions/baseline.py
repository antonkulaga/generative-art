"""The baseline transition: a linear crossfade between two fitted images. Not model output, and labelled so.

The blend is computed in float64 on the 8-bit sRGB code values (not in linear light) and rounded half to even:
frame i = rint((1 - t) * A + t * B) with t = i / (N - 1), so frame 0 is exactly the fitted A and frame N-1
exactly the fitted B.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from PIL import Image

from .frames import FRAME_PATTERN, WHITE, fit_image, frame_name, open_image, sha256_file, write_mp4

LABEL = "baseline crossfade (not model output)"
BLEND = "linear in float64 on 8-bit sRGB code values, rounded half to even; t = i / (num_frames - 1)"


def crossfade_frames(a: np.ndarray, b: np.ndarray, num_frames: int) -> list[np.ndarray]:
    """N frames blending uint8 RGB arrays a -> b; endpoints are a and b exactly."""
    if num_frames < 2:
        raise ValueError(f"num_frames must be at least 2, got {num_frames}")
    if a.shape != b.shape:
        raise ValueError(f"frames differ in shape: {a.shape} vs {b.shape}")
    af = a.astype(np.float64)
    bf = b.astype(np.float64)
    out = []
    for i in range(num_frames):
        t = i / (num_frames - 1)
        out.append(np.rint((1.0 - t) * af + t * bf).astype(np.uint8))
    return out


def crossfade(
    image_a: Path,
    image_b: Path,
    out_dir: Path,
    num_frames: int,
    fps: float,
    width: int,
    height: int,
    pad_color: tuple[int, int, int] = WHITE,
    overwrite: bool = False,
) -> dict:
    """Write frame_0000.png ..., clip.mp4 and run.json into out_dir; return the run record.

    Refuses an out_dir that already holds frames or a clip unless `overwrite`, which removes them first, so a
    shorter run never leaves a longer run's tail behind.
    """
    image_a, image_b, out_dir = Path(image_a), Path(image_b), Path(out_dir)
    if fps <= 0:
        raise ValueError(f"fps must be positive, got {fps}")
    img_a = open_image(image_a)
    img_b = open_image(image_b)
    out_dir.mkdir(parents=True, exist_ok=True)
    stale = sorted(p for p in out_dir.iterdir() if FRAME_PATTERN.match(p.name) or p.name in ("clip.mp4", "run.json"))
    if stale:
        if not overwrite:
            raise FileExistsError(
                f"{out_dir} already holds {len(stale)} output file(s) (e.g. {stale[0].name}); pass overwrite to replace"
            )
        for p in stale:
            p.unlink()

    fit_a, place_a = fit_image(img_a, width, height, pad_color)
    fit_b, place_b = fit_image(img_b, width, height, pad_color)
    frames = crossfade_frames(np.asarray(fit_a), np.asarray(fit_b), num_frames)

    frame_paths = []
    for i, frame in enumerate(frames):
        p = out_dir / frame_name(i)
        Image.fromarray(frame).save(p)
        frame_paths.append(p)
    clip_path = out_dir / "clip.mp4"
    write_mp4(frames, clip_path, fps)

    record = {
        "label": LABEL,
        "method": "crossfade",
        "blend": BLEND,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "inputs": [
            {
                "role": role,
                "path": str(path.resolve()),
                "sha256": sha256_file(path),
                "size": list(img.size),
                "placement": place.as_dict(),
            }
            for role, path, img, place in (("a", image_a, img_a, place_a), ("b", image_b, img_b, place_b))
        ],
        "output_size": [width, height],
        "pad_color": list(pad_color),
        "num_frames": num_frames,
        "fps": fps,
        "outputs": {
            "frames": [str(p.resolve()) for p in frame_paths],
            "clip": str(clip_path.resolve()),
        },
    }
    (out_dir / "run.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return record
