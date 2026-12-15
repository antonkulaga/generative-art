"""Pass one image through the LTX-Video 0.9.8 video autoencoder (VAE) N times, as a single video frame.

Each pass encodes the previous pass's decoded frame and decodes it again: no sampling, no prompt, no
text encoder, no transformer, no upscaler. Only the VAE weights of ltxv-2b-0.9.8-distilled run.

What one pass is, exactly (all recorded in run.json):
- input: the previous pass's frame as 8-bit RGB (pass 0 is the letterboxed input), mapped to [-1, 1]
  as the vendor does (x / 127.5 - 1), shaped (1, 3, 1, H, W). The vendor's conditioning preprocessing
  (Gaussian blur + CRF compression in load_image_to_tensor_with_resize_and_crop) is NOT applied: this
  measures the VAE alone.
- encode: vae.encode(x).latent_dist, then the posterior's mode (its mean) by default, so encoding is
  deterministic; the vendor's vae_encode() draws .sample() instead (offered as --latent sample).
  Latents are normalised per channel as the vendor pipeline does (vae_per_channel_normalize=True).
- decode: as the vendor pipeline's final decode, with the decoder's timestep conditioning given
  --decode-timestep (default: the 0.9.8 distilled config's decode_timestep) and the latent mixed with
  Gaussian noise at --decode-noise-scale (default 0: no noise; the config's value is 0.025). Noise, when
  asked for, is drawn from a generator seeded with seed + pass index.
- output: (x / 2 + 0.5) clamped to [0, 1], times 255, rounded to uint8: the frame as a saved and
  reloaded PNG would be. That uint8 frame is the next pass's input.

Run it with the environment under $GENART_ROOT/ltx/env (see vae_passes.sbatch). `--dry-run` checks the
input and the checkpoint path and writes pass_0000.png (the letterboxed input) and dry_run.json.
"""

from __future__ import annotations

import argparse
import sys
import time

T0 = time.monotonic()


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        description="LTX-Video 0.9.8 VAE only: encode/decode one image as a single frame, N passes in a row.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("--image", required=True, help="input image")
    p.add_argument("--out-dir", required=True, help="directory for pass_NNNN.png, sheet.png, run.json "
                                                    "(must not hold a run.json)")
    p.add_argument("--passes", type=int, default=30, help="number of encode/decode passes")
    p.add_argument("--save", default="0,1,2,5,10,20,30",
                   help="comma-separated pass indices to save as PNG (0 = the letterboxed input)")
    p.add_argument("--height", type=int, default=512, help="multiple of 32")
    p.add_argument("--width", type=int, default=768, help="multiple of 32")
    p.add_argument("--pad", choices=["white", "border"], default="white",
                   help="letterbox fill: white, or the median colour of the image's outermost pixel ring")
    p.add_argument("--dtype", choices=["fp16", "bf16", "fp32"], default="fp32", help="VAE dtype")
    p.add_argument("--device", default="cuda:0", help="cuda:N or cpu")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--latent", choices=["mode", "sample"], default="mode",
                   help="mode: the posterior mean (deterministic); sample: a draw, as the vendor's vae_encode")
    p.add_argument("--decode-timestep", type=float, default=None,
                   help="decoder timestep conditioning; default: decode_timestep of the vendor config")
    p.add_argument("--decode-noise-scale", type=float, default=0.0,
                   help="noise mixed into the latent before decoding (vendor config: 0.025); 0 = none")
    p.add_argument("--ltx-revision", default="8984fa25007f376c1a299016d0957a37a2f797bb",
                   help="commit of hf.co/Lightricks/LTX-Video holding the checkpoint")
    p.add_argument("--dry-run", action="store_true",
                   help="check the input and checkpoint path, write pass_0000.png and dry_run.json; no model")
    return p.parse_args(argv)


ARGS = parse_args() if __name__ == "__main__" else None

import torch  # noqa: E402

if ARGS is not None and not ARGS.dry_run and ARGS.device.startswith("cuda"):
    # Touch the GPU at once: a card with no process reads as free to other launchers.
    torch.cuda.init()

import datetime as dt  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import os  # noqa: E402
import random  # noqa: E402
import subprocess  # noqa: E402
import traceback  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import yaml  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

LTX_REPO = "Lightricks/LTX-Video"
CHECKPOINT = "ltxv-2b-0.9.8-distilled.safetensors"
CONFIG = "ltxv-2b-0.9.8-distilled.yaml"
LICENCE = ("LTX-Video Open Weights License 0.X "
           "(hf.co/Lightricks/LTX-Video/blob/main/LTX-Video-Open-Weights-License-0.X.txt)")
CODE_LICENCE = "Apache-2.0 (github.com/Lightricks/LTX-Video)"
DTYPES = {"bf16": torch.bfloat16, "fp16": torch.float16, "fp32": torch.float32}


class Refusal(Exception):
    """A missing or invalid input: exit code 2."""


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_state(path: Path) -> dict:
    def run(*cmd):
        r = subprocess.run(["git", "-C", str(path), *cmd], capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else None

    commit = run("rev-parse", "HEAD")
    if commit is None:
        return {"commit": "unknown (git failed or absent)", "dirty": "unknown"}
    status = run("status", "--porcelain", "--untracked-files=no")
    return {"commit": commit, "dirty": None if status is None else bool(status)}


def vendor_dir() -> Path:
    import ltx_video

    return Path(ltx_video.__file__).resolve().parent.parent


def letterbox(src: Path, width: int, height: int, pad: str) -> tuple[Image.Image, dict]:
    """Fit the whole image inside width x height, keep its aspect, pad the rest. Never crops.
    (Same procedure as experiments/keyframe_transitions/ltx_pair.py, copied so this script's hash covers it.)"""
    img = Image.open(src)
    img.load()
    mode_in = img.mode
    img = img.convert("RGB")
    w0, h0 = img.size
    arr = np.asarray(img)
    ring = np.concatenate([arr[0], arr[-1], arr[:, 0], arr[:, -1]], axis=0).astype(np.float64)
    border_median = [int(v) for v in np.median(ring, axis=0)]
    fill = tuple(border_median) if pad == "border" else (255, 255, 255)
    scale = min(width / w0, height / h0)
    w1, h1 = max(1, round(w0 * scale)), max(1, round(h0 * scale))
    resized = img.resize((w1, h1), Image.Resampling.LANCZOS) if (w1, h1) != (w0, h0) else img
    canvas = Image.new("RGB", (width, height), fill)
    x0, y0 = (width - w1) // 2, (height - h1) // 2
    canvas.paste(resized, (x0, y0))
    info = {"source_size": [w0, h0], "source_mode": mode_in, "scale": round(scale, 6),
            "resample": "LANCZOS" if (w1, h1) != (w0, h0) else "none",
            "placed_box_xywh": [x0, y0, w1, h1], "pad_mode": pad, "pad_rgb": list(fill),
            "border_ring_median_rgb": border_median, "cropped": False}
    return canvas, info


def compare(a: np.ndarray, b: np.ndarray) -> dict:
    """PSNR (dB, peak 255) and mean absolute difference (0..255 scale) between two uint8 images."""
    d = a.astype(np.float64) - b.astype(np.float64)
    mse = float(np.mean(d * d))
    return {"psnr_db": None if mse == 0 else round(10 * math.log10(255.0 ** 2 / mse), 4),
            "identical": mse == 0,
            "mad": round(float(np.mean(np.abs(d))), 4),
            "max_abs": int(np.max(np.abs(d)))}


def make_sheet(frames: list[tuple[int, np.ndarray]], title: str, path: Path) -> None:
    thumb_w = min(384, frames[0][1].shape[1])
    tiles = []
    for idx, arr in frames:
        im = Image.fromarray(arr)
        th = round(im.height * thumb_w / im.width)
        tiles.append((idx, im.resize((thumb_w, th), Image.Resampling.LANCZOS)))
    font = ImageFont.load_default(size=18)
    tfont = ImageFont.load_default(size=16)
    gap, label_h, title_h = 8, 28, 34
    th = tiles[0][1].height
    W = gap + len(tiles) * (thumb_w + gap)
    H = title_h + th + label_h + gap
    sheet = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(sheet)
    d.text((gap, 8), title, fill=(0, 0, 0), font=tfont)
    for i, (idx, im) in enumerate(tiles):
        x = gap + i * (thumb_w + gap)
        sheet.paste(im, (x, title_h))
        d.rectangle([x - 1, title_h - 1, x + thumb_w, title_h + th], outline=(160, 160, 160))
        d.text((x + thumb_w // 2, title_h + th + 4), f"pass {idx}", fill=(0, 0, 0), font=font, anchor="mt")
    sheet.save(path)


def main(args) -> int:
    started = utc_now()
    t_start = time.monotonic()
    out_dir = Path(args.out_dir)
    run: dict = {"status": "started", "start_utc": started, "argv": sys.argv,
                 "label": "model output",
                 "label_note": "pass_0000.png is the letterboxed input (not touched by the model); "
                               "every later pass is model output of the VAE alone"}
    try:
        # ---------- validate everything before any model loads ----------
        src = Path(args.image)
        if not src.is_file():
            raise Refusal(f"--image {src} does not exist or is not a file")
        if args.height % 32 or args.width % 32 or args.height <= 0 or args.width <= 0:
            raise Refusal(f"--height/--width must be positive multiples of 32, got {args.height}x{args.width}")
        if args.passes < 1:
            raise Refusal(f"--passes must be >= 1, got {args.passes}")
        try:
            save = sorted({int(s) for s in args.save.split(",") if s.strip()})
        except ValueError as e:
            raise Refusal(f"--save must be comma-separated integers, got {args.save!r}") from e
        bad = [s for s in save if not 0 <= s <= args.passes]
        if bad:
            raise Refusal(f"--save indices {bad} outside 0..{args.passes}")
        if not save:
            raise Refusal("--save names no pass")
        if not 0.0 <= args.decode_noise_scale <= 1.0:
            raise Refusal(f"--decode-noise-scale must be in [0, 1], got {args.decode_noise_scale}")
        if (out_dir / "run.json").exists():
            raise Refusal(f"{out_dir}/run.json exists: refusing to overwrite an earlier run")
        out_dir.mkdir(parents=True, exist_ok=True)

        vdir = vendor_dir()
        cfg_path = vdir / "configs" / CONFIG
        if not cfg_path.is_file():
            raise Refusal(f"vendor config {cfg_path} does not exist")
        cfg = yaml.safe_load(cfg_path.read_text())
        if cfg.get("checkpoint_path") != CHECKPOINT:
            raise Refusal(f"{cfg_path} names checkpoint {cfg.get('checkpoint_path')}, expected {CHECKPOINT}")
        decode_timestep = args.decode_timestep if args.decode_timestep is not None else cfg.get("decode_timestep")
        if decode_timestep is None:
            raise Refusal(f"no --decode-timestep given and {cfg_path} has no decode_timestep")

        from huggingface_hub import hf_hub_download

        try:
            ckpt = hf_hub_download(LTX_REPO, CHECKPOINT, revision=args.ltx_revision, local_files_only=True)
        except Exception as e:  # noqa: BLE001
            raise Refusal(f"{LTX_REPO}/{CHECKPOINT}@{args.ltx_revision} is not in the local HF cache "
                          f"(HF_HOME={os.environ.get('HF_HOME')}): {type(e).__name__}: {e}") from e

        img0, box = letterbox(src, args.width, args.height, args.pad)
        x0 = np.asarray(img0, dtype=np.uint8).copy()
        if 0 in save:
            img0.save(out_dir / "pass_0000.png")

        script = Path(__file__).resolve()
        run.update({
            "model": {"repo": LTX_REPO, "checkpoint_file": CHECKPOINT, "revision": args.ltx_revision,
                      "path": ckpt, "bytes": os.path.getsize(ckpt), "licence": LICENCE,
                      "code_licence": CODE_LICENCE},
            "component_run": "VAE only (CausalVideoAutoencoder encode + decode); no transformer, no text "
                             "encoder, no upscaler, no prompt, no denoising",
            "vendor": {"path": str(vdir), **git_state(vdir)},
            "vendor_config": {"path": str(cfg_path), "sha256": sha256(cfg_path),
                              "decode_timestep": cfg.get("decode_timestep"),
                              "decode_noise_scale": cfg.get("decode_noise_scale")},
            "repository": git_state(script.parent),
            "script": {"path": str(script), "sha256": sha256(script)},
            "input": {"path": str(src.resolve()), "sha256": sha256(src), "letterbox": box,
                      "size_hw": [args.height, args.width]},
            "passes": args.passes, "saved_passes": save, "seed": args.seed,
            "procedure": {
                "frames_per_pass": 1,
                "input_scaling": "uint8 RGB / 127.5 - 1, shape (1, 3, 1, H, W)",
                "vendor_preprocessing": "not applied (no blur, no CRF compression)",
                "latent": ("posterior mode (mean), deterministic" if args.latent == "mode"
                           else "posterior sample (as the vendor's vae_encode), seeded with seed + pass"),
                "latent_normalisation": "per channel (vae_per_channel_normalize=True, as the vendor pipeline)",
                "decode_timestep": decode_timestep,
                "decode_noise_scale": args.decode_noise_scale,
                "decode_noise_formula": "latents * (1 - s) + randn * s (vendor pipeline); s = 0 means no noise",
                "tone_map_compression": 0.0,
                "output_scaling": "(x / 2 + 0.5).clamp(0, 1) * 255, rounded",
                "between_passes": "decoded frame quantised to 8-bit RGB (as a saved and reloaded PNG) "
                                  "before the next encode",
            },
            "dtype": args.dtype,
            "device": args.device,
            "environment": {"python": sys.version.split()[0], "torch": torch.__version__,
                            "torch_cuda": torch.version.cuda,
                            "CUDA_VISIBLE_DEVICES": os.environ.get("CUDA_VISIBLE_DEVICES"),
                            "SLURM_JOB_ID": os.environ.get("SLURM_JOB_ID"),
                            "torch_threads": torch.get_num_threads()},
        })

        if args.dry_run:
            run["label"] = "none (dry run: no model output)"
            run["status"] = ("dry-run: input letterboxed, config and checkpoint resolved; no model loaded"
                             + ("; pass_0000.png is the letterboxed input" if 0 in save else ""))
            return 0

        # ---------- model run ----------
        dev = torch.device(args.device)
        if dev.type == "cuda":
            if not torch.cuda.is_available():
                raise Refusal("CUDA is not available")
            if (dev.index or 0) >= torch.cuda.device_count():
                raise Refusal(f"{args.device} requested but only {torch.cuda.device_count()} CUDA device(s) "
                              f"visible (CUDA_VISIBLE_DEVICES={os.environ.get('CUDA_VISIBLE_DEVICES')})")
            run["device_name"] = torch.cuda.get_device_name(dev)
            run["device_capability"] = list(torch.cuda.get_device_capability(dev))
            if args.dtype == "bf16" and torch.cuda.get_device_capability(dev) < (8, 0):
                print("WARNING: bf16 on a pre-Ampere card: no native bf16; expect slow or failing kernels",
                      file=sys.stderr, flush=True)
            torch.cuda.reset_peak_memory_stats(dev)
        else:
            import platform

            run["device_name"] = f"cpu ({platform.processor() or platform.machine()})"
        torch.backends.cudnn.benchmark = False
        torch.backends.cudnn.deterministic = True
        run["determinism"] = {"cudnn.deterministic": True, "cudnn.benchmark": False,
                              "use_deterministic_algorithms": False}

        from ltx_video.models.autoencoders.causal_video_autoencoder import CausalVideoAutoencoder
        from ltx_video.models.autoencoders.vae_encode import normalize_latents, vae_decode

        random.seed(args.seed)
        np.random.seed(args.seed)
        torch.manual_seed(args.seed)

        t = time.monotonic()
        vae = CausalVideoAutoencoder.from_pretrained(ckpt).to(DTYPES[args.dtype]).to(dev).eval()
        load_s = round(time.monotonic() - t, 2)
        inject = sorted({n for n, m in vae.named_modules() if getattr(m, "inject_noise", False)})
        run["vae"] = {
            "class": "CausalVideoAutoencoder",
            "parameters": sum(p.numel() for p in vae.parameters()),
            "decoder_timestep_conditioning": bool(vae.decoder.timestep_conditioning),
            "encoder_latent_log_var": getattr(vae.encoder, "latent_log_var", None),
            "spatial_downscale": vae.spatial_downscale_factor,
            "modules_with_inject_noise": inject,
        }
        if inject:
            print(f"NOTE: {len(inject)} decoder module(s) inject noise internally; seeded per pass "
                  f"(seed + pass), see run.json vae.modules_with_inject_noise", file=sys.stderr, flush=True)
        run["vae"]["internal_noise_note"] = (
            "decoder modules inject noise; torch seeded with seed + pass before each decode" if inject
            else "no module has inject_noise set: with --latent mode and noise scale 0 the decode draws no "
                 "random numbers")

        metrics = []
        prev = x0
        frames_saved = [(0, x0)] if 0 in save else []
        t_loop = time.monotonic()
        with torch.no_grad():
            for k in range(1, args.passes + 1):
                tp = time.monotonic()
                torch.manual_seed(args.seed + k)
                gen = torch.Generator(device=dev).manual_seed(args.seed + k)
                x = torch.from_numpy(prev).to(dev).permute(2, 0, 1).float().div(127.5).sub(1.0)
                x = x[None, :, None].to(DTYPES[args.dtype])  # (1, 3, 1, H, W)
                post = vae.encode(x).latent_dist
                # gen lives on dev, the device of the VAE and of every tensor built here (a cuda
                # generator cannot draw a cpu tensor, and the reverse).
                lat = post.mode() if args.latent == "mode" else post.sample(generator=gen)
                lat = normalize_latents(lat, vae, vae_per_channel_normalize=True)
                if not torch.isfinite(lat).all():
                    raise RuntimeError(f"pass {k}: non-finite latent in {args.dtype}")
                lat_stats = {"shape": list(lat.shape), "mean": round(float(lat.float().mean()), 5),
                             "std": round(float(lat.float().std()), 5)}
                ts = None
                if vae.decoder.timestep_conditioning:
                    s = args.decode_noise_scale
                    if s > 0:
                        noise = torch.randn(lat.shape, generator=gen, device=dev, dtype=lat.dtype)
                        lat = lat * (1 - s) + noise * s
                    ts = torch.tensor([decode_timestep], device=dev)
                elif args.decode_noise_scale > 0:
                    raise Refusal("decoder has no timestep conditioning: the vendor adds no decode noise then; "
                                  "refusing --decode-noise-scale > 0")
                out = vae_decode(lat, vae, is_video=True, vae_per_channel_normalize=True, timestep=ts)
                if not torch.isfinite(out).all():
                    raise RuntimeError(f"pass {k}: non-finite values in the decoded frame ({args.dtype}); "
                                       "try --dtype fp32")
                if tuple(out.shape) != (1, 3, 1, args.height, args.width):
                    raise RuntimeError(f"pass {k}: decoded shape {tuple(out.shape)}, expected "
                                       f"(1, 3, 1, {args.height}, {args.width})")
                o = out[0, :, 0].float()
                clipped = float(((o < -1) | (o > 1)).float().mean())
                cur = ((o / 2 + 0.5).clamp(0, 1) * 255).round().to(torch.uint8).permute(1, 2, 0).cpu().numpy()
                m = {"pass": k, "vs_pass0": compare(cur, x0), "vs_previous": compare(cur, prev),
                     "fraction_clipped": round(clipped, 6), "latent": lat_stats,
                     "seconds": round(time.monotonic() - tp, 3)}
                metrics.append(m)
                print(f"pass {k:3d}: vs0 psnr={m['vs_pass0']['psnr_db']} mad={m['vs_pass0']['mad']}  "
                      f"vsprev psnr={m['vs_previous']['psnr_db']} mad={m['vs_previous']['mad']}  "
                      f"{m['seconds']}s", flush=True)
                if k in save:
                    Image.fromarray(cur).save(out_dir / f"pass_{k:04d}.png")
                    frames_saved.append((k, cur))
                prev = cur

        run["metrics_note"] = ("full frame, uint8 RGB; PSNR in dB with peak 255 (null when identical); "
                               "mad = mean absolute difference on the 0..255 scale")
        run["metrics"] = metrics
        run["outputs"] = {"saved": {str(i): str(out_dir / f"pass_{i:04d}.png") for i, _ in frames_saved}}
        try:
            title = (f"model output: LTX-Video 0.9.8 VAE only, {args.passes} encode/decode passes of one frame, "
                     f"{args.height}x{args.width}, {args.dtype}, decode t={decode_timestep}, "
                     f"noise={args.decode_noise_scale}; pass 0 = letterboxed input")
            make_sheet(frames_saved, title, out_dir / "sheet.png")
            run["outputs"]["sheet"] = str(out_dir / "sheet.png")
        except Exception as e:  # noqa: BLE001
            run["outputs"]["sheet"] = f"not written: {type(e).__name__}: {e}"
            print(f"WARNING: sheet.png not written: {e}", file=sys.stderr, flush=True)
        run["timings"] = {"model_load_s": load_s, "passes_s": round(time.monotonic() - t_loop, 2)}
        run["status"] = "ok (process finished; the images have not been looked at yet)"
        return 0
    except Refusal as e:
        run["status"] = "refused"
        run["error"] = str(e)
        print(f"REFUSED: {e}", file=sys.stderr, flush=True)
        return 2
    except Exception as e:  # noqa: BLE001
        run["status"] = "failed"
        run["error"] = f"{type(e).__name__}: {e}"
        run["traceback"] = traceback.format_exc()
        print(f"FAILED: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        traceback.print_exc()
        return 1
    finally:
        if not args.dry_run and args.device.startswith("cuda") and torch.cuda.is_available():
            d = torch.device(args.device)
            run["peak_vram"] = {"device": args.device, "max_allocated_bytes": torch.cuda.max_memory_allocated(d),
                                "max_reserved_bytes": torch.cuda.max_memory_reserved(d)}
        elif not args.dry_run:
            run["peak_vram"] = "not applicable (cpu)"
        run["end_utc"] = utc_now()
        run["runtime_s"] = round(time.monotonic() - t_start, 2)
        run["seconds_from_process_start"] = round(time.monotonic() - T0, 2)
        if out_dir.is_dir() and not (run["status"] == "refused" and (out_dir / "run.json").exists()):
            name = "run.json" if not args.dry_run else "dry_run.json"
            (out_dir / name).write_text(json.dumps(run, indent=2, default=str) + "\n")
            print(f"wrote {out_dir / name}: status={run['status']}", flush=True)


if __name__ == "__main__":
    sys.exit(main(ARGS))
