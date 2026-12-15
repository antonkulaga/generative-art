"""Give several images to MapAnything (Apache-2.0) as if they were views of one scene; draw the scene it predicts.

One forward pass: per image a depth map, a camera and 3D points in a shared world. Writes points.npz, run.json, views.png (inputs,
depth, the whole cloud from each predicted camera, a plan from above) and flight.mp4 (a flight from camera to camera).
Needs a GPU and the cached weights; `--redraw OUT_DIR` draws again from points.npz without either.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
import imageio
import matplotlib
import numpy as np
import torch
from PIL import Image

matplotlib.use("Agg")
import matplotlib.pyplot as plt

MODEL, REVISION = "facebook/map-anything-apache", "00f9c245bbcb60522d1ed7f9e9d88462c6e3f38a"
SOURCE_COLOURS = np.array([[230, 120, 40], [50, 120, 200], [60, 160, 90], [170, 80, 170]], dtype=np.uint8)


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def splat(points, colours, eye, rot, focal, w, h, radius=1):
    """Nearest-point drawing: each point covers a small square, the closest one wins; white where nothing is."""
    cam = (points - eye) @ rot
    keep = cam[:, 2] > 1e-3
    cam, col = cam[keep], colours[keep]
    u = np.round(cam[:, 0] / cam[:, 2] * focal + w / 2).astype(int)
    v = np.round(cam[:, 1] / cam[:, 2] * focal + h / 2).astype(int)
    depth, image = np.full(h * w, np.inf), np.full((h * w, 3), 255, dtype=np.uint8)
    for du in range(-radius, radius + 1):
        for dv in range(-radius, radius + 1):
            uu, vv = u + du, v + dv
            ok = (uu >= 0) & (uu < w) & (vv >= 0) & (vv < h)
            idx, z, c = vv[ok] * w + uu[ok], cam[ok, 2], col[ok]
            order = np.argsort(-z, kind="stable")  # far first, so the nearest is written last
            idx, z, c = idx[order], z[order], c[order]
            near = np.full(h * w, np.inf)
            near[idx] = z
            tmp = np.zeros((h * w, 3), dtype=np.uint8)
            tmp[idx] = c
            better = near < depth
            depth[better], image[better] = near[better], tmp[better]
    return image.reshape(h, w, 3)


def draw(out_dir):
    """views.png and flight.mp4 from points.npz alone (no model, no GPU)."""
    d = np.load(out_dir / "points.npz")
    pts, cols, src, poses = d["points"], d["colours"], d["source"], d["poses"]
    imgs, names, n = d["images"], [str(x) for x in d["names"]], len(d["names"])
    h, w = imgs.shape[1:3]
    scale = 544 / h
    W, H = int(w * scale) // 2 * 2, 544
    focals = []
    for i in range(n):  # each camera's own zoom, from where its own points fall
        c = (pts[src == i] - poses[i][:3, 3]) @ poses[i][:3, :3]
        focals.append(w / 2 / np.percentile(np.abs(c[:, 0] / c[:, 2]), 99.8) * scale)
    by_source = SOURCE_COLOURS[src % len(SOURCE_COLOURS)]

    fig, ax = plt.subplots(4, n + 1, figsize=(4.6 * (n + 1), 14))
    for a in ax.flat:
        a.axis("off")
    for i in range(n):
        tint = SOURCE_COLOURS[i] / 255
        ax[0, i].imshow(imgs[i]), ax[0, i].set_title(f"input {i + 1}: {names[i]}", fontsize=10, color=tint)
        dm = d["depths"][i]
        ax[1, i].imshow(dm, cmap="viridis_r", vmax=np.nanpercentile(dm, 95))
        ax[1, i].set_title("depth it predicts (yellow near)", fontsize=10)
        view = (poses[i][:3, 3], poses[i][:3, :3], focals[i], W, H)
        ax[2, i].imshow(splat(pts, cols, *view)), ax[2, i].set_title(f"the whole scene from camera {i + 1}", fontsize=10)
        ax[3, i].imshow(splat(pts, by_source, *view)), ax[3, i].set_title("same, coloured by source image", fontsize=10)
    # Plan: seen from above in the first camera's frame, with every camera and the way it looks.
    local = (pts - poses[0][:3, 3]) @ poses[0][:3, :3]
    lim = np.percentile(np.abs(local[:, [0, 2]]), 97) * 1.1
    rng = np.random.default_rng(0).permutation(len(local))[:60000]
    for row, c in ((2, cols), (3, by_source)):
        a = ax[row, n]
        a.axis("on"), a.scatter(local[rng, 0], local[rng, 2], s=0.4, c=c[rng] / 255, linewidths=0)
        for i in range(n):
            o = (poses[i][:3, 3] - poses[0][:3, 3]) @ poses[0][:3, :3]
            f = poses[0][:3, :3].T @ poses[i][:3, 2]
            a.annotate("", xy=(o[0] + f[0] * lim * 0.25, o[2] + f[2] * lim * 0.25), xytext=(o[0], o[2]),
                       arrowprops={"arrowstyle": "-|>", "lw": 2.5, "color": SOURCE_COLOURS[i] / 255})
            a.text(o[0], o[2], f" {i + 1}", fontsize=13, weight="bold", color=SOURCE_COLOURS[i] / 255)
        a.set(xlim=(-lim, lim), ylim=(-lim, lim), aspect="equal", xticks=[], yticks=[])
        a.set_title("plan from above; arrows: cameras", fontsize=10)
    fig.suptitle(str(d["title"]), fontsize=13, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(out_dir / "views.png", dpi=100)
    plt.close(fig)

    from scipy.spatial.transform import Rotation, Slerp
    turn = Slerp(np.arange(n), Rotation.from_matrix(poses[:, :3, :3]))
    with imageio.get_writer(out_dir / "flight.mp4", fps=24, codec="libx264", quality=8) as vid:
        for leg in range(n - 1):
            for k in [0.0] * 18 + list(np.linspace(0, 1, 84)):
                t = leg + k * k * (3 - 2 * k)
                i, u = min(int(t), n - 2), t - min(int(t), n - 2)
                eye = poses[i][:3, 3] * (1 - u) + poses[i + 1][:3, 3] * u
                frame = splat(pts, cols, eye, turn(t).as_matrix(), focals[i] * (1 - u) + focals[i + 1] * u, W, H)
                vid.append_data(frame)
        for _ in range(24):
            vid.append_data(frame)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", nargs="+", required=True, type=Path)
    ap.add_argument("--names", nargs="+", required=True, help="one label per image")
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--title", required=True)
    args = ap.parse_args()
    torch.cuda.init()
    missing = [str(p) for p in args.images if not p.is_file()]
    if missing or len(args.names) != len(args.images) or (args.out_dir / "run.json").exists():
        print(f"REFUSED: missing {missing}, or names do not match images, or run.json exists", file=sys.stderr)
        return 2
    args.out_dir.mkdir(parents=True, exist_ok=True)
    start, t0 = now(), time.monotonic()

    from huggingface_hub import snapshot_download
    from mapanything.models import MapAnything
    from mapanything.utils.image import load_images

    model = MapAnything.from_pretrained(snapshot_download(
        MODEL, revision=REVISION, local_files_only=True, allow_patterns=["*.json", "*.safetensors"])).to("cuda").eval()
    views = load_images([str(p) for p in args.images])
    h, w = views[0]["img"].shape[-2:]
    kept = []
    for p in args.images:  # the loader scales to cover one common size and cuts the rest: say how much is left
        iw, ih = Image.open(p).size
        s = max(w / iw, h / ih)
        kept.append(round((w * h) / (iw * s * ih * s), 3))
    t1 = time.monotonic()
    preds = model.infer(views, memory_efficient_inference=True, minibatch_size=1, use_amp=True, amp_dtype="fp16",
                        apply_mask=True, mask_edges=True)
    infer_s = time.monotonic() - t1

    pts, cols, src, depths, imgs, poses, conf = [], [], [], [], [], [], []
    for i, pr in enumerate(preds):
        mask = pr["mask"][0, ..., 0].bool().cpu().numpy()
        p3 = pr["pts3d"][0].float().cpu().numpy()
        im = (pr["img_no_norm"][0].float().cpu().numpy() * 255).clip(0, 255).astype(np.uint8)
        mask &= np.isfinite(p3).all(-1)
        pts.append(p3[mask]), cols.append(im[mask]), src.append(np.full(mask.sum(), i))
        depths.append(np.where(mask, pr["depth_z"][0, ..., 0].float().cpu().numpy(), np.nan))
        imgs.append(im), poses.append(pr["camera_poses"][0].float().cpu().numpy())
        conf.append(float(pr["conf"].float().median()))
    pts, cols, src = np.concatenate(pts), np.concatenate(cols), np.concatenate(src)
    if not len(pts):
        raise RuntimeError("the model kept no points")
    med = float(np.nanmedian(depths[0]))
    rel = []
    for i, pose in enumerate(poses):
        r = poses[0][:3, :3].T @ pose[:3, :3]
        rel.append({"image": args.names[i], "median_depth": round(float(np.nanmedian(depths[i])), 3),
                    "median_confidence": round(conf[i], 3), "points": int((src == i).sum()),
                    "share_of_image_kept_by_loader": kept[i],
                    "camera_move_from_first_in_median_depths": round(float(np.linalg.norm(pose[:3, 3] - poses[0][:3, 3]) / med), 3),
                    "camera_turn_from_first_deg": round(float(np.degrees(np.arccos(np.clip((np.trace(r) - 1) / 2, -1, 1)))), 1)})

    np.savez_compressed(args.out_dir / "points.npz", points=pts.astype(np.float32), colours=cols, source=src.astype(np.uint8),
                        poses=np.stack(poses),
                        intrinsics=np.stack([pr["intrinsics"][0].float().cpu().numpy() for pr in preds]),
                        images=np.stack(imgs), depths=np.stack(depths), names=np.array(args.names), title=args.title)
    draw(args.out_dir)
    run = {"label": "model output", "status": "ok (process finished; the pictures have not been looked at yet)",
           "model_id": MODEL, "model_revision": REVISION, "model_license": "Apache-2.0", "dtype": "fp32 weights, fp16 autocast",
           "device": torch.cuda.get_device_name(0), "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2),
           "inputs": [{"path": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in args.images],
           "input_size_hw": [h, w], "cameras": rel, "inference_seconds": round(infer_s, 2),
           "runtime_seconds": round(time.monotonic() - t0, 1), "start_utc": start, "end_utc": now(),
           "drawing": "points drawn as small squares by this script; no surface, no inpainting, white where the model has nothing",
           "job_id": os.environ.get("SLURM_JOB_ID")}
    (args.out_dir / "run.json").write_text(json.dumps(run, indent=2) + "\n")
    print(json.dumps({k: run[k] for k in ("cameras", "peak_vram_gb", "inference_seconds", "runtime_seconds")}, indent=1))
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--redraw"]:
        sys.exit(draw(Path(sys.argv[2])))
    sys.exit(main())
