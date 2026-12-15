"""CLI: a DINOv3-correspondence-guided warp between two images, next to a plain crossfade.

uv run python -m generative_art.correspondence.run --a A.png --b B.png --out DIR --frames 49

Writes frame_0000.png..., transition.mp4, matches.png, contact_sheet.png, run.json into DIR.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageDraw

from . import LABEL
from .match import (
    MODEL_ID, load_encoder, load_rgb, mutual_matches, patch_contrast, patch_features, quantiles, valid_patches,
)
from .warp import WarpParams, canvas_size, crossfade_frame, flow_field, letterbox, warp_frame

CONTACT_TS = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def cached_features(enc, img, path: Path, long_side: int, cache_dir: Path | None):
    """Patch features, read from / written to cache_dir keyed by the file's sha256, model, revision and size."""
    if cache_dir is None:
        return patch_features(enc, img, long_side), "not cached"
    key = f"{sha256(path)}_{enc.model_id.replace('/', '--')}_{enc.revision}_{long_side}.pt"
    f = cache_dir / key
    if f.is_file():
        return torch.load(f), "cache hit"
    feats = patch_features(enc, img, long_side)
    cache_dir.mkdir(parents=True, exist_ok=True)
    torch.save(feats, f)
    return feats, "computed and cached"


def score_colour(s: float, lo: float, hi: float) -> tuple[int, int, int]:
    """Blue (low) -> yellow -> red (high)."""
    u = 0.0 if hi <= lo else float(np.clip((s - lo) / (hi - lo), 0, 1))
    if u < 0.5:
        v = u / 0.5
        return int(40 + 215 * v), int(80 + 175 * v), int(255 * (1 - v))
    v = (u - 0.5) / 0.5
    return 255, int(255 * (1 - v)), 0


def draw_matches(ca: np.ndarray, cb: np.ndarray, pa: np.ndarray, pb: np.ndarray, scores: np.ndarray,
                 top: int, title: str) -> Image.Image:
    h, w = ca.shape[:2]
    band = 22
    img = Image.new("RGB", (2 * w + 10, h + 2 * band), (255, 255, 255))
    img.paste(Image.fromarray(ca), (0, band))
    img.paste(Image.fromarray(cb), (w + 10, band))
    d = ImageDraw.Draw(img)
    d.text((4, 4), title, fill=(0, 0, 0))
    n = min(top, len(scores))
    if n:
        lo, hi = float(scores[:n].min()), float(scores[:n].max())
        for i in reversed(range(n)):  # strongest drawn last, on top
            c = score_colour(scores[i], lo, hi)
            xa, ya = pa[i]
            xb, yb = pb[i]
            d.line([(xa, ya + band), (xb + w + 10, yb + band)], fill=c, width=1)
            d.ellipse([xa - 2, ya + band - 2, xa + 2, ya + band + 2], fill=c)
            d.ellipse([xb + w + 8, yb + band - 2, xb + w + 12, yb + band + 2], fill=c)
        legend = f"top {n} mutual matches by cosine; colour blue={lo:.2f} .. red={hi:.2f}"
    else:
        legend = "no mutual matches above the score threshold"
    d.text((4, h + band + 4), legend, fill=(0, 0, 0))
    return img


def contact_sheet(ca, cb, pa, pb, scores, params, mode: str, caption: str, tile_w: int = 256) -> Image.Image:
    h, w = ca.shape[:2]
    tile_h = round(h * tile_w / w)
    pad, top_band, left = 6, 40, 110
    sheet = Image.new("RGB", (left + len(CONTACT_TS) * (tile_w + pad), top_band + 2 * (tile_h + pad) + 24), "white")
    d = ImageDraw.Draw(sheet)
    d.text((4, 4), caption, fill=(0, 0, 0))
    rows = [("crossfade", lambda t: crossfade_frame(ca, cb, t)),
            ("corresp. warp" if mode == "warp" else "warp=FALLBACK", lambda t: warp_frame(ca, cb, pa, pb, scores, t, params)[0])]
    for r, (name, fn) in enumerate(rows):
        y = top_band + r * (tile_h + pad)
        d.text((4, y + tile_h // 2), name, fill=(0, 0, 0))
        for c, t in enumerate(CONTACT_TS):
            x = left + c * (tile_w + pad)
            sheet.paste(Image.fromarray(fn(t)).resize((tile_w, tile_h), Image.BILINEAR), (x, y))
            if r == 0:
                d.text((x, top_band - 14), f"t={t:.1f}", fill=(0, 0, 0))
    return sheet


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--a", required=True, type=Path)
    ap.add_argument("--b", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--frames", type=int, default=49)
    ap.add_argument("--fps", type=int, default=12)
    ap.add_argument("--model", default=MODEL_ID)
    ap.add_argument("--feature-long-side", type=int, default=768, help="long side for the encoder, rounded to 16")
    ap.add_argument("--canvas-long-side", type=int, default=768)
    ap.add_argument("--min-score", type=float, default=0.3, help="mutual matches below this cosine are dropped")
    ap.add_argument("--min-contrast", type=float, default=0.0,
                    help="patches whose grey-level std (0..1) is below this take part in no match (0 = off)")
    ap.add_argument("--border-patches", type=int, default=1,
                    help="the outermost rings of patches (film edges, black bars) take part in no match")
    ap.add_argument("--cache-dir", type=Path, default=None, help="where patch features are cached (optional)")
    ap.add_argument("--sigma", type=float, default=40.0)
    ap.add_argument("--lam", type=float, default=1.0)
    ap.add_argument("--step", type=int, default=8)
    ap.add_argument("--top-lines", type=int, default=150)
    ap.add_argument("--threads", type=int, default=4)
    args = ap.parse_args(argv)

    if args.frames < 2:
        ap.error("--frames must be at least 2")
    for p in (args.a, args.b):
        if not p.is_file():
            ap.error(f"input not found: {p}")
    torch.set_num_threads(args.threads)
    t0 = time.time()
    args.out.mkdir(parents=True, exist_ok=True)
    device = "cpu"

    img_a, img_b = load_rgb(args.a), load_rgb(args.b)
    enc = load_encoder(args.model, device)
    t_load = time.time()
    fa, cache_a = cached_features(enc, img_a, args.a, args.feature_long_side, args.cache_dir)
    fb, cache_b = cached_features(enc, img_b, args.b, args.feature_long_side, args.cache_dir)
    t_feat = time.time()
    valid_a = valid_patches(patch_contrast(img_a, args.feature_long_side, enc.patch_size), args.min_contrast,
                            args.border_patches)
    valid_b = valid_patches(patch_contrast(img_b, args.feature_long_side, enc.patch_size), args.min_contrast,
                            args.border_patches)
    m_all = mutual_matches(fa, fb, img_a.size, img_b.size, valid_a, valid_b)
    m = m_all.filtered(args.min_score)

    cw, ch = canvas_size(img_a.width, img_a.height, args.canvas_long_side)
    cw, ch = cw - cw % 2, ch - ch % 2  # even sides for the H.264 encoder
    ca, lba = letterbox(img_a, cw, ch)
    cb, lbb = letterbox(img_b, cw, ch)
    pa, pb = lba.apply(m.pts_a), lbb.apply(m.pts_b)
    params = WarpParams(sigma=args.sigma, lam=args.lam, step=args.step)

    if m.n_mutual == 0:
        mode = "crossfade_fallback"
        reason = f"no mutual matches with cosine >= {args.min_score}; the flow is zero, so the warp IS a crossfade"
        print(f"WARNING: {reason}", file=sys.stderr)
    else:
        mode, reason = "warp", None

    # how well a smooth field explains the matches: residual of each match against D_0 at its A position
    disp = pb - pa
    if m.n_mutual:
        f0 = flow_field(pa, disp, m.scores, cw, ch, params.sigma, params.lam, params.step).numpy()
        xi = np.clip(pa[:, 0].astype(int), 0, cw - 1)
        yi = np.clip(pa[:, 1].astype(int), 0, ch - 1)
        resid = np.linalg.norm(f0[yi, xi] - disp, axis=1)
        mags = np.linalg.norm(disp, axis=1)
    else:
        resid = mags = np.zeros(0)

    ts = np.linspace(0.0, 1.0, args.frames)
    frames = []
    for i, t in enumerate(ts):
        fr, _ = warp_frame(ca, cb, pa, pb, m.scores, float(t), params)
        Image.fromarray(fr).save(args.out / f"frame_{i:04d}.png")
        frames.append(fr)
    endpoints_exact = bool(np.array_equal(frames[0], ca) and np.array_equal(frames[-1], cb))

    import imageio.v2 as iio

    with iio.get_writer(args.out / "transition.mp4", fps=args.fps, codec="libx264", quality=8,
                        macro_block_size=1) as wr:
        for fr in frames:
            wr.append_data(fr)

    name_a, name_b = args.a.name, args.b.name
    draw_matches(ca, cb, pa, pb, m.scores, args.top_lines,
                 f"{LABEL} | matches {name_a} (left) -> {name_b} (right)").save(args.out / "matches.png")
    caption = (f"{LABEL}. Top: crossfade. Bottom: warp ({mode}). A={name_a} B={name_b}. "
               f"mutual={m_all.n_mutual} kept={m.n_mutual} (cos>={args.min_score})")
    contact_sheet(ca, cb, pa, pb, m.scores, params, mode, caption).save(args.out / "contact_sheet.png")

    record = {
        "label": LABEL,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": mode,
        "fallback_reason": reason,
        "inputs": {
            "a": {"path": str(args.a.resolve()), "sha256": sha256(args.a), "size": list(img_a.size)},
            "b": {"path": str(args.b.resolve()), "sha256": sha256(args.b), "size": list(img_b.size)},
        },
        "model": {"id": enc.model_id, "revision": enc.revision, "patch_size": enc.patch_size,
                  "num_register_tokens": enc.num_register_tokens},
        "feature_grid": {"a": list(m_all.grid_a), "b": list(m_all.grid_b)},
        "n_patches": {"a": m_all.n_patches_a, "b": m_all.n_patches_b},
        "n_patches_excluded_border_or_flat": {"a": int((~valid_a).sum()), "b": int((~valid_b).sum())},
        "feature_cache": {"a": cache_a, "b": cache_b},
        "mutual_matches": {
            "n": m_all.n_mutual,
            "fraction_of_smaller_grid": round(m_all.mutual_fraction, 4),
            "fraction_of_smaller_grid_note": "denominator counts all patches, flat ones included",
            "score_quantiles": quantiles(m_all.scores),
        },
        "kept_matches": {
            "n": m.n_mutual,
            "fraction_of_smaller_grid": round(m.mutual_fraction, 4),
            "score_quantiles": quantiles(m.scores),
            "displacement_px_quantiles": quantiles(mags),
            "smooth_field_residual_px_quantiles": quantiles(resid),
        },
        "best_cosine_per_a_patch_quantiles": quantiles(m_all.best_scores_a),
        "canvas": {"width": cw, "height": ch},
        "endpoints_exact": endpoints_exact,
        "parameters": {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items()},
        "outputs": {"frames_dir": str(args.out.resolve()), "n_frames": args.frames,
                    "mp4": "transition.mp4", "matches": "matches.png", "contact_sheet": "contact_sheet.png"},
        "runtime_seconds": {"model_load": round(t_load - t0, 2), "features": round(t_feat - t_load, 2),
                            "total": round(time.time() - t0, 2)},
        "device": device,
        "torch_threads": torch.get_num_threads(),
        "python": platform.python_version(),
    }
    (args.out / "run.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: record[k] for k in ("mode", "mutual_matches", "kept_matches", "endpoints_exact",
                                             "runtime_seconds")}, indent=1))
    return 0


if __name__ == "__main__":
    os.environ.setdefault("OMP_NUM_THREADS", "4")
    raise SystemExit(main())
