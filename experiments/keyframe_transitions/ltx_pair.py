"""Generate one keyframe transition clip (image A at frame 0, image B at the last frame) with LTX-Video.

Model: Lightricks LTX-Video, checkpoint ltxv-2b-0.9.8-distilled, through the official repository's
pipeline classes (github.com/Lightricks/LTX-Video, ltx_video package), multi-scale as its config
configs/ltxv-2b-0.9.8-distilled.yaml says: a first pass at ~2/3 resolution, the 0.9.8 spatial latent
upscaler, a second pass at full resolution.

Differences from the vendor's inference.py, all on purpose:
- Each input image is letterboxed (fit inside the target size, aspect kept, padded) instead of the
  vendor's centre crop: the inputs are artworks whose margins carry meaning.
- The T5 text encoder runs on its own device (cpu or a second card) and is freed before the video
  transformer runs; the prompts are encoded once and passed as embeddings.
- Weights are read from the local Hugging Face cache only, at pinned revisions; nothing is
  downloaded at run time, a missing file is an error.
- dtypes are flags (bf16 is the vendor's; fp16 is offered for cards without fast bf16).
- No prompt enhancement (the vendor enables it for prompts under 120 words; it needs two more
  models, Florence-2 and Llama-3.2-3B).

Run it with the environment under $GENART_ROOT/ltx/env (see ltx_pair.sbatch). `--dry-run` checks
inputs, config and weight paths and writes the letterboxed conditioning images, without a GPU.
"""

from __future__ import annotations

import argparse
import sys
import time

T0 = time.monotonic()


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        description="LTX-Video 2B 0.9.8 distilled: first-frame/last-frame transition between two images.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("--image-a", required=True, help="image placed at frame 0")
    p.add_argument("--image-b", required=True, help="image placed at the last frame")
    p.add_argument("--out-dir", required=True, help="directory for the mp4, frames/, run.json (must not hold a run.json)")
    p.add_argument("--prompt", required=True, help="text prompt describing the transition")
    p.add_argument(
        "--negative-prompt",
        default="worst quality, inconsistent motion, blurry, jittery, distorted",
        help="vendor default; with the distilled config's guidance_scale=1 it has no effect on sampling",
    )
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--height", type=int, default=512, help="multiple of 32")
    p.add_argument("--width", type=int, default=768, help="multiple of 32")
    p.add_argument("--num-frames", type=int, default=97, help="8k+1 (e.g. 49, 97, 121)")
    p.add_argument("--frame-rate", type=int, default=24)
    p.add_argument("--strength-a", type=float, default=1.0, help="conditioning strength of image A, 0..1")
    p.add_argument("--strength-b", type=float, default=1.0, help="conditioning strength of image B, 0..1")
    p.add_argument("--image-cond-noise-scale", type=float, default=0.15, help="vendor default")
    p.add_argument("--pad", choices=["border", "white"], default="border",
                   help="letterbox fill: median colour of the image's outermost pixel ring, or white")
    p.add_argument("--config", default=None,
                   help="pipeline yaml; default: the vendor's configs/ltxv-2b-0.9.8-distilled.yaml")
    p.add_argument("--ltx-revision", default="8984fa25007f376c1a299016d0957a37a2f797bb",
                   help="commit of hf.co/Lightricks/LTX-Video holding the checkpoint and upscaler")
    p.add_argument("--text-encoder-revision", default="b89adadeccd9ead2adcb9fa2825d3fabec48d404",
                   help="commit of the text-encoder repo the config names (PixArt-alpha/PixArt-XL-2-1024-MS)")
    # Devices and memory.
    p.add_argument("--device", default="cuda:0", help="device of the transformer, VAE and upscaler")
    p.add_argument("--text-encoder-device", default="cuda:0",
                   help="cpu, cuda:0, cuda:1, ...; on a 11 GB card put it on a second card or cpu")
    p.add_argument("--dtype", choices=["bf16", "fp16", "fp32"], default="bf16",
                   help="transformer dtype (vendor: bf16; Turing cards have no fast bf16: try fp16)")
    p.add_argument("--vae-dtype", choices=["bf16", "fp16", "fp32"], default=None, help="default: --dtype")
    p.add_argument("--text-encoder-dtype", choices=["bf16", "fp16", "fp32"], default=None,
                   help="default: fp32 on cpu, else --dtype (fp32 T5-XXL is ~19 GB: cpu only)")
    p.add_argument("--offload", choices=["none", "model"], default="none",
                   help="model: the vendor's offload_to_cpu (transformer to cpu after each denoising pass, "
                        "so the VAE decode has the card)")
    p.add_argument("--vae-tiling", choices=["none", "hw", "z", "hwz"], default="none",
                   help="VAE decode tiling. CAUTION: the vendor's tiled decode paths drop the decoder's "
                        "timestep conditioning (decode_timestep), so tiled output may differ in look")
    p.add_argument("--z-tile", type=int, default=16, help="latent frames per z tile (multiple of 8)")
    p.add_argument("--dry-run", action="store_true",
                   help="check inputs, config and weight paths, write the letterboxed inputs; no model, no GPU")
    return p.parse_args(argv)


ARGS = parse_args() if __name__ == "__main__" else None

import torch  # noqa: E402

if ARGS is not None and not ARGS.dry_run:
    # Touch the GPU at once: a card with no process reads as free to other launchers.
    torch.cuda.init()

import datetime as dt  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import subprocess  # noqa: E402
import traceback  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import yaml  # noqa: E402
from PIL import Image  # noqa: E402

LTX_REPO = "Lightricks/LTX-Video"
LICENCE = {
    "ltxv-2b-0.9.8-distilled.safetensors": "LTX-Video Open Weights License 0.X (hf.co/Lightricks/LTX-Video/blob/main/LTX-Video-Open-Weights-License-0.X.txt)",
    "ltxv-spatial-upscaler-0.9.8.safetensors": "LTX-Video Open Weights License 0.X (hf.co/Lightricks/LTX-Video/blob/main/LTX-Video-Open-Weights-License-0.X.txt)",
    "PixArt-alpha/PixArt-XL-2-1024-MS": "openrail++ (repo card); the text encoder is Google's T5-v1.1-XXL (Apache-2.0)",
    "code": "Apache-2.0 (github.com/Lightricks/LTX-Video)",
}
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
    """Fit the whole image inside width x height, keep its aspect, pad the rest. Never crops."""
    img = Image.open(src)
    img.load()
    mode_in = img.mode
    img = img.convert("RGB")
    w0, h0 = img.size
    arr = np.asarray(img)
    ring = np.concatenate([arr[0], arr[-1], arr[:, 0], arr[:, -1]], axis=0).astype(np.float64)
    border_median = [int(v) for v in np.median(ring, axis=0)]
    border_std = [round(float(v), 2) for v in ring.std(axis=0)]
    fill = tuple(border_median) if pad == "border" else (255, 255, 255)
    scale = min(width / w0, height / h0)
    w1, h1 = max(1, round(w0 * scale)), max(1, round(h0 * scale))
    resized = img.resize((w1, h1), Image.Resampling.LANCZOS) if (w1, h1) != (w0, h0) else img
    canvas = Image.new("RGB", (width, height), fill)
    x0, y0 = (width - w1) // 2, (height - h1) // 2
    canvas.paste(resized, (x0, y0))
    info = {
        "source_size": [w0, h0],
        "source_mode": mode_in,
        "scale": round(scale, 6),
        "resample": "LANCZOS" if (w1, h1) != (w0, h0) else "none",
        "placed_box_xywh": [x0, y0, w1, h1],
        "pad_mode": pad,
        "pad_rgb": list(fill),
        "border_ring_median_rgb": border_median,
        "border_ring_std_rgb": border_std,
        "cropped": False,
    }
    return canvas, info


def resolve_weights(cfg: dict, args) -> dict:
    """Every weight file from the local HF cache at a pinned revision; a miss is a refusal."""
    from huggingface_hub import hf_hub_download, snapshot_download

    out = {}
    for key in ("checkpoint_path", "spatial_upscaler_model_path"):
        fn = cfg.get(key)
        if not fn:
            if key == "spatial_upscaler_model_path" and cfg.get("pipeline_type") == "multi-scale":
                raise Refusal("config is multi-scale but names no spatial_upscaler_model_path")
            continue
        try:
            path = hf_hub_download(LTX_REPO, fn, revision=args.ltx_revision, local_files_only=True)
        except Exception as e:  # noqa: BLE001
            raise Refusal(f"{LTX_REPO}/{fn}@{args.ltx_revision} is not in the local HF cache "
                          f"(HF_HOME={os.environ.get('HF_HOME')}): {type(e).__name__}: {e}") from e
        out[key] = {"repo": LTX_REPO, "filename": fn, "revision": args.ltx_revision, "path": path,
                    "bytes": os.path.getsize(path), "licence": LICENCE.get(fn, "unknown")}
    te = cfg["text_encoder_model_name_or_path"]
    try:
        te_dir = snapshot_download(te, revision=args.text_encoder_revision, local_files_only=True,
                                   allow_patterns=["text_encoder/*", "tokenizer/*"])
    except Exception as e:  # noqa: BLE001
        raise Refusal(f"text encoder {te}@{args.text_encoder_revision} not in the local HF cache: {e}") from e
    idx = Path(te_dir) / "text_encoder" / "model.safetensors.index.json"
    if not idx.is_file():
        raise Refusal(f"text encoder index missing: {idx}")
    shards = sorted(set(json.loads(idx.read_text())["weight_map"].values()))
    missing = [s for s in shards if not (Path(te_dir) / "text_encoder" / s).is_file()]
    for f in ("spiece.model", "tokenizer_config.json"):
        if not (Path(te_dir) / "tokenizer" / f).is_file():
            missing.append(f"tokenizer/{f}")
    if missing:
        raise Refusal(f"text encoder files missing from {te_dir}: {missing}")
    out["text_encoder"] = {"repo": te, "revision": args.text_encoder_revision, "path": te_dir,
                           "shards": shards,
                           "bytes": sum(os.path.getsize(Path(te_dir) / "text_encoder" / s) for s in shards),
                           "licence": LICENCE.get(te, "unknown")}
    return out


def encode_prompts(te_path: str, prompt: str, negative: str, device: str, dtype, max_tokens: int):
    """T5 encoding as the vendor's LTXVideoPipeline.encode_prompt does it, on its own device."""
    from transformers import T5EncoderModel, T5Tokenizer

    tok = T5Tokenizer.from_pretrained(te_path, subfolder="tokenizer", local_files_only=True)
    # torch_dtype at load time keeps T5's `wo` layers in fp32 under fp16 (transformers' _keep_in_fp32_modules).
    te = T5EncoderModel.from_pretrained(te_path, subfolder="text_encoder", torch_dtype=dtype,
                                        local_files_only=True, low_cpu_mem_usage=True).to(device).eval()
    res = []
    with torch.no_grad():
        for text in (prompt, negative):
            t = tok([text.strip()], padding="max_length", max_length=max_tokens, truncation=True,
                    add_special_tokens=True, return_tensors="pt")
            mask = t.attention_mask.to(device)
            emb = te(t.input_ids.to(device), attention_mask=mask)[0]
            if not torch.isfinite(emb).all():
                raise RuntimeError(f"text encoder produced non-finite embeddings in {dtype} on {device}")
            res.append((emb.float().cpu(), t.attention_mask.cpu()))
    truncated = len(tok([prompt.strip()], add_special_tokens=True).input_ids[0]) > max_tokens
    del te
    if str(device).startswith("cuda"):
        torch.cuda.empty_cache()
    return res, truncated


def main(args) -> int:
    started = utc_now()
    t_start = time.monotonic()
    out_dir = Path(args.out_dir)
    run: dict = {"status": "started", "start_utc": started, "argv": sys.argv}
    try:
        # ---------- validate everything before any model loads ----------
        for name in ("image_a", "image_b"):
            p = Path(getattr(args, name))
            if not p.is_file():
                raise Refusal(f"--{name.replace('_', '-')} {p} does not exist or is not a file")
        if args.height % 32 or args.width % 32 or args.height <= 0 or args.width <= 0:
            raise Refusal(f"--height/--width must be positive multiples of 32, got {args.height}x{args.width}")
        if args.num_frames < 9 or (args.num_frames - 1) % 8:
            raise Refusal(f"--num-frames must be 8k+1 and >= 9, got {args.num_frames}")
        for s in (args.strength_a, args.strength_b):
            if not 0.0 <= s <= 1.0:
                raise Refusal(f"conditioning strengths must be in [0, 1], got {s}")
        if (out_dir / "run.json").exists():
            raise Refusal(f"{out_dir}/run.json exists: refusing to overwrite an earlier run")
        out_dir.mkdir(parents=True, exist_ok=True)

        vdir = vendor_dir()
        cfg_path = Path(args.config) if args.config else vdir / "configs" / "ltxv-2b-0.9.8-distilled.yaml"
        if not cfg_path.is_file():
            raise Refusal(f"pipeline config {cfg_path} does not exist")
        cfg = yaml.safe_load(cfg_path.read_text())
        weights = resolve_weights(cfg, args)

        vae_dtype_name = args.vae_dtype or args.dtype
        te_dtype_name = args.text_encoder_dtype or ("fp32" if args.text_encoder_device == "cpu" else args.dtype)
        last = args.num_frames - 1
        inputs = {}
        for key, src, frame, strength in (("a", args.image_a, 0, args.strength_a),
                                          ("b", args.image_b, last, args.strength_b)):
            img, info = letterbox(Path(src), args.width, args.height, args.pad)
            cond_path = out_dir / f"cond_{key}_letterboxed.png"
            img.save(cond_path)
            inputs[key] = {"path": str(Path(src).resolve()), "sha256": sha256(Path(src)), "frame": frame,
                           "strength": strength, "letterbox": info, "conditioning_png": str(cond_path)}

        run.update({
            "model": {"repo": LTX_REPO, "checkpoint": weights["checkpoint_path"],
                      "spatial_upscaler": weights.get("spatial_upscaler_model_path"),
                      "text_encoder": weights["text_encoder"], "code_licence": LICENCE["code"]},
            "pipeline_config": {"path": str(cfg_path), "sha256": sha256(cfg_path), "content": cfg},
            "vendor": {"path": str(vdir), **git_state(vdir)},
            "repository": git_state(Path(__file__).resolve().parent),
            "script": {"path": str(Path(__file__).resolve()), "sha256": sha256(Path(__file__).resolve())},
            "prompt": args.prompt, "negative_prompt": args.negative_prompt, "seed": args.seed,
            "params": {"height": args.height, "width": args.width, "num_frames": args.num_frames,
                       "frame_rate": args.frame_rate, "image_cond_noise_scale": args.image_cond_noise_scale,
                       "prompt_enhancement": False, "pad": args.pad},
            "conditioning": inputs,
            "dtype": {"transformer": args.dtype, "vae": vae_dtype_name, "text_encoder": te_dtype_name,
                      "spatial_upscaler": "fp32 (as stored; latents cast in and out)"},
            "devices": {"main": args.device, "text_encoder": args.text_encoder_device},
            "offload": args.offload, "vae_tiling": args.vae_tiling,
            "z_tile": args.z_tile if "z" in args.vae_tiling else None,
            "environment": {"python": sys.version.split()[0], "torch": torch.__version__,
                            "torch_cuda": torch.version.cuda,
                            "CUDA_VISIBLE_DEVICES": os.environ.get("CUDA_VISIBLE_DEVICES"),
                            "SLURM_JOB_ID": os.environ.get("SLURM_JOB_ID")},
        })

        if args.dry_run:
            run["status"] = "dry-run: inputs, config and weights resolved; no model loaded"
            return 0

        # ---------- GPU run ----------
        if not torch.cuda.is_available():
            raise Refusal("CUDA is not available (not a dry run)")
        n_dev = torch.cuda.device_count()
        for d in {args.device, args.text_encoder_device}:
            if d.startswith("cuda:") and int(d.split(":")[1]) >= n_dev:
                raise Refusal(f"device {d} requested but only {n_dev} CUDA device(s) visible "
                              f"(CUDA_VISIBLE_DEVICES={os.environ.get('CUDA_VISIBLE_DEVICES')})")
        run["environment"]["devices"] = [
            {"index": i, "name": torch.cuda.get_device_name(i),
             "capability": list(torch.cuda.get_device_capability(i)),
             "total_bytes": torch.cuda.get_device_properties(i).total_memory} for i in range(n_dev)]
        run["environment"]["bf16_supported_reported"] = torch.cuda.is_bf16_supported()
        main_cap = torch.cuda.get_device_capability(torch.device(args.device))
        if "bf16" in (args.dtype, vae_dtype_name) and main_cap < (8, 0):
            print(f"WARNING: bf16 requested on a compute-capability {main_cap} card: no native bf16 "
                  "tensor cores; expect slow or failing kernels. Try --dtype fp16.", file=sys.stderr, flush=True)
        for i in range(n_dev):
            torch.cuda.reset_peak_memory_stats(i)

        from ltx_video.inference import load_image_to_tensor_with_resize_and_crop, seed_everething
        from ltx_video.models.autoencoders.causal_video_autoencoder import CausalVideoAutoencoder
        from ltx_video.models.autoencoders.latent_upsampler import LatentUpsampler
        from ltx_video.models.transformers.symmetric_patchifier import SymmetricPatchifier
        from ltx_video.models.transformers.transformer3d import Transformer3DModel
        from ltx_video.pipelines.pipeline_ltx_video import (ConditioningItem, LTXMultiScalePipeline,
                                                            LTXVideoPipeline)
        from ltx_video.schedulers.rf import RectifiedFlowScheduler
        from ltx_video.utils.skip_layer_strategy import SkipLayerStrategy
        from safetensors import safe_open
        from transformers import T5Tokenizer

        timings = {}
        t = time.monotonic()
        max_tokens = 256  # the vendor pipeline's text_encoder_max_tokens default
        (pos, neg), truncated = encode_prompts(weights["text_encoder"]["path"], args.prompt, args.negative_prompt,
                                               args.text_encoder_device, DTYPES[te_dtype_name], max_tokens)
        run["prompt_truncated_at_256_tokens"] = truncated
        timings["text_encoding_s"] = round(time.monotonic() - t, 2)

        t = time.monotonic()
        ckpt = weights["checkpoint_path"]["path"]
        with safe_open(ckpt, framework="pt") as f:
            allowed = json.loads(f.metadata()["config"]).get("allowed_inference_steps")
        dev = torch.device(args.device)
        vae = CausalVideoAutoencoder.from_pretrained(ckpt).to(DTYPES[vae_dtype_name])
        transformer = Transformer3DModel.from_pretrained(ckpt).to(DTYPES[args.dtype])
        sampler = cfg.get("sampler")
        if sampler == "from_checkpoint" or not sampler:
            scheduler = RectifiedFlowScheduler.from_pretrained(ckpt)
        else:
            scheduler = RectifiedFlowScheduler(sampler=("Uniform" if sampler.lower() == "uniform" else "LinearQuadratic"))
        tokenizer = T5Tokenizer.from_pretrained(weights["text_encoder"]["path"], subfolder="tokenizer",
                                                local_files_only=True)
        class PinnedDevicePipeline(LTXVideoPipeline):
            # The vendor's offload_to_cpu moves the transformer to the cpu after the first pass; the library then
            # reads the pipeline's device from that module, and the second pass asks for cpu noise (job 6882576).
            @property
            def _execution_device(self):
                return torch.device(dev)

        pipe = PinnedDevicePipeline(
            transformer=transformer.to(dev), patchifier=SymmetricPatchifier(patch_size=1), text_encoder=None,
            tokenizer=tokenizer, scheduler=scheduler, vae=vae.to(dev),
            prompt_enhancer_image_caption_model=None, prompt_enhancer_image_caption_processor=None,
            prompt_enhancer_llm_model=None, prompt_enhancer_llm_tokenizer=None,
            allowed_inference_steps=allowed,
        )
        if "hw" in args.vae_tiling:
            vae.enable_hw_tiling()
        if "z" in args.vae_tiling:
            vae.enable_z_tiling(args.z_tile)

        multi_scale = cfg.get("pipeline_type") == "multi-scale"
        if multi_scale:
            ups = LatentUpsampler.from_pretrained(weights["spatial_upscaler_model_path"]["path"]).to(dev).eval()

            class CastingMultiScale(LTXMultiScalePipeline):
                # The upscaler is stored in fp32; cast latents in and back so any transformer dtype works.
                def _upsample_latents(self, up, latents):
                    return super()._upsample_latents(up, latents.to(up.dtype)).to(latents.dtype)

            runner = CastingMultiScale(pipe, latent_upsampler=ups)
        else:
            runner = pipe
        timings["model_load_s"] = round(time.monotonic() - t, 2)

        seed_everething(args.seed)
        cond_items = []
        for key in ("a", "b"):
            # Vendor preprocessing (light blur + CRF-style compression) on the letterboxed image;
            # its crop is a no-op here because the image already has the target size.
            img = Image.open(inputs[key]["conditioning_png"]).convert("RGB")
            tensor = load_image_to_tensor_with_resize_and_crop(img, args.height, args.width, just_crop=True)
            assert tuple(tensor.shape[-2:]) == (args.height, args.width), tensor.shape
            cond_items.append(ConditioningItem(tensor, inputs[key]["frame"], inputs[key]["strength"]))

        pcfg = dict(cfg)
        stg_mode = pcfg.pop("stg_mode", "attention_values").lower()
        skip = {"stg_av": SkipLayerStrategy.AttentionValues, "attention_values": SkipLayerStrategy.AttentionValues,
                "stg_as": SkipLayerStrategy.AttentionSkip, "attention_skip": SkipLayerStrategy.AttentionSkip,
                "stg_r": SkipLayerStrategy.Residual, "residual": SkipLayerStrategy.Residual,
                "stg_t": SkipLayerStrategy.TransformerBlock, "transformer_block": SkipLayerStrategy.TransformerBlock}[stg_mode]
        emb_dtype = DTYPES[args.dtype]
        t = time.monotonic()
        with torch.no_grad():
            result = runner(
                **pcfg,
                skip_layer_strategy=skip,
                generator=torch.Generator(device=dev).manual_seed(args.seed),
                output_type="pt",
                callback_on_step_end=None,
                height=args.height, width=args.width, num_frames=args.num_frames, frame_rate=args.frame_rate,
                prompt=None, negative_prompt=None,
                prompt_embeds=pos[0].to(dev, emb_dtype), prompt_attention_mask=pos[1].to(dev),
                negative_prompt_embeds=neg[0].to(dev, emb_dtype), negative_prompt_attention_mask=neg[1].to(dev),
                media_items=None, conditioning_items=cond_items, is_video=True, vae_per_channel_normalize=True,
                image_cond_noise_scale=args.image_cond_noise_scale, mixed_precision=False,
                offload_to_cpu=(args.offload == "model"), device=dev, enhance_prompt=False,
            )
        torch.cuda.synchronize()
        timings["generation_s"] = round(time.monotonic() - t, 2)
        video = result.images  # (B, C, F, H, W) in [0, 1]
        if not torch.isfinite(video).all():
            raise RuntimeError(f"non-finite values in the decoded video (dtype {args.dtype}/{vae_dtype_name}): "
                               "numerical overflow; try --dtype bf16 on an Ampere card or --vae-dtype fp32")
        frames = (video[0].permute(1, 2, 3, 0).float().clamp(0, 1).cpu().numpy() * 255).round().astype(np.uint8)
        if frames.shape[0] != args.num_frames:
            raise RuntimeError(f"pipeline returned {frames.shape[0]} frames, expected {args.num_frames}")

        fdir = out_dir / "frames"
        fdir.mkdir(exist_ok=True)
        for i, fr in enumerate(frames):
            Image.fromarray(fr).save(fdir / f"frame_{i:04d}.png")
        import imageio

        mp4 = out_dir / "clip.mp4"
        with imageio.get_writer(mp4, fps=args.frame_rate, codec="libx264", quality=8,
                                macro_block_size=16) as w:
            for fr in frames:
                w.append_data(fr)
        run["outputs"] = {"mp4": str(mp4), "frames_dir": str(fdir), "n_frames": int(frames.shape[0]),
                          "frame_size_hw": list(frames.shape[1:3]), "mp4_sha256": sha256(mp4)}
        run["timings"] = timings
        run["status"] = "ok (process finished; the clip has not been looked at yet)"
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
        if torch.cuda.is_available() and not args.dry_run:
            run["peak_vram"] = [
                {"device": f"cuda:{i}", "name": torch.cuda.get_device_name(i),
                 "max_allocated_bytes": torch.cuda.max_memory_allocated(i),
                 "max_reserved_bytes": torch.cuda.max_memory_reserved(i)}
                for i in range(torch.cuda.device_count())]
        run["end_utc"] = utc_now()
        run["runtime_s"] = round(time.monotonic() - t_start, 2)
        run["seconds_from_process_start"] = round(time.monotonic() - T0, 2)
        if out_dir.is_dir() and not (run["status"] == "refused" and (out_dir / "run.json").exists()):
            name = "run.json" if not args.dry_run else "dry_run.json"
            (out_dir / name).write_text(json.dumps(run, indent=2, default=str) + "\n")
            print(f"wrote {out_dir / name}: status={run['status']}", flush=True)


if __name__ == "__main__":
    sys.exit(main(ARGS))
