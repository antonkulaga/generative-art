"""One Yume-5B-720P exploration clip from one image and one short action sequence.

Thin headless driver around the vendor's single-GPU interface, `webapp_single_gpu.py` of
https://github.com/stdstu12/YUME: its `load_wan()` and `long_generate()` are called directly, the
Flask server is never started. One action is one segment of `frame_zero` frames; segments after the
first continue from the last (`continue_from_last`), exactly as the web demo's "continue" button.

The vendor's long_generate does not pass a seed to `Yume.generate` (it draws a random one); this
driver wraps `generate` to pass `seed + segment` and seeds torch's global generator before each
segment, so a run is repeatable. The InternVL caption refinement is off unless --refine-internvl
names a local InternVL3-2B-Instruct directory (the README says it may be removed).

After generation it writes run.json next to the clips. Run with the vendor environment's Python.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import torch

# Touch the GPU before anything slow, so the card shows a process from the first seconds.
# --dry-check and --help run without a GPU: they validate inputs and import the vendor module only.
_NO_GPU = any(f in sys.argv for f in ("--dry-check", "-h", "--help"))
if not _NO_GPU:
    if not torch.cuda.is_available():
        sys.exit("yume_single: CUDA is not available; refusing to start (Yume needs a GPU).")
    torch.cuda.init()
    _HOLD = torch.zeros(1, device="cuda")

MODEL_ID = "stdstu123/Yume-5B-720P"
MODEL_REVISION = "b117c778405246a0b932d7ec5873b01a4840da3a"
LICENCE = "Apache-2.0 (code: YUME repository LICENSE; weights: model card license field)"

MOVES = ("W", "A", "S", "D", "W+A", "W+D", "S+D", "S+A", "None")
ROTATIONS = ("→", "←", "↑", "↓", "↑→", "↑←", "↓→", "↓←", "·")
ROT_ALIASES = {"right": "→", "left": "←", "up": "↑", "down": "↓", "up-right": "↑→",
               "up-left": "↑←", "down-right": "↓→", "down-left": "↓←", "none": "·", ".": "·"}


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def parse_actions(text: str) -> list[tuple[str, str]]:
    """'W:·, W:·, None:←' -> [('W','·'), ('W','·'), ('None','←')]. Refuses unknown keys."""
    actions = []
    for item in [a.strip() for a in text.replace(";", ",").split(",") if a.strip()]:
        if ":" not in item:
            raise SystemExit(f"yume_single: action {item!r} is not MOVE:ROTATION (e.g. W:· or None:←)")
        move, rot = (p.strip() for p in item.split(":", 1))
        rot = ROT_ALIASES.get(rot.lower(), rot)
        if move not in MOVES:
            raise SystemExit(f"yume_single: move {move!r} not in {MOVES}")
        if rot not in ROTATIONS:
            raise SystemExit(f"yume_single: rotation {rot!r} not in {ROTATIONS} (or {sorted(ROT_ALIASES)})")
        actions.append((move, rot))
    if not actions:
        raise SystemExit("yume_single: empty action sequence")
    return actions


def resolve_ckpt(ckpt_dir: str | None) -> Path:
    if ckpt_dir:
        p = Path(ckpt_dir)
    else:
        from huggingface_hub import snapshot_download
        p = Path(snapshot_download(MODEL_ID, revision=MODEL_REVISION, local_files_only=True))
    needed = ["diffusion_pytorch_model.safetensors", "models_t5_umt5-xxl-enc-bf16.pth",
              "Wan2.2_VAE.pth", "config.json", "google/umt5-xxl/tokenizer.json"]
    missing = [n for n in needed if not (p / n).is_file()]
    if missing:
        raise SystemExit(f"yume_single: checkpoint dir {p} lacks {missing}; refusing to start")
    return p


def count_frames(path: Path) -> int | None:
    try:
        import imageio.v3 as iio
        return sum(1 for _ in iio.imiter(path, plugin="pyav"))
    except Exception as e:  # counting is a report, not a result: say unknown
        print(f"yume_single: could not count frames of {path}: {e}", file=sys.stderr)
        return None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--vendor", required=True, help="clone of stdstu12/YUME")
    ap.add_argument("--image", required=True)
    ap.add_argument("--prompt", required=True, help="scene text appended after the camera sentence")
    ap.add_argument("--actions", required=True,
                    help="MOVE:ROTATION per segment, separated by , or ; e.g. 'W:·;W:·;None:←'")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--steps", type=int, default=50, help="web demo default 50; README: 4 to 50")
    ap.add_argument("--frame-zero", type=int, default=32, help="visible frames per segment (demo default 32)")
    ap.add_argument("--shift", type=float, default=5.0)
    ap.add_argument("--fps", type=int, default=16)
    ap.add_argument("--resolution", choices=["704x1280", "544x960"], default="704x1280")
    ap.add_argument("--memory-opt", action="store_true", help="demo's memory_optimization (DiT to CPU around T5/VAE)")
    ap.add_argument("--vae-memory-opt", action="store_true", help="demo's tiled VAE decode")
    ap.add_argument("--ckpt-dir", default=None, help="default: the pinned HF snapshot, local files only")
    ap.add_argument("--refine-internvl", default=None, help="local InternVL3-2B-Instruct dir; off if unset")
    ap.add_argument("--dry-check", action="store_true",
                    help="no GPU: validate inputs, resolve weights, import the vendor demo module, load "
                         "the config and T5 tokenizer, then exit without generating")
    a = ap.parse_args()

    start_iso, t0 = utc_now(), time.time()
    vendor = Path(a.vendor).resolve()
    image = Path(a.image).resolve()
    out_dir = Path(a.out_dir).resolve()
    if not (vendor / "webapp_single_gpu.py").is_file():
        raise SystemExit(f"yume_single: {vendor} is not a YUME clone (no webapp_single_gpu.py)")
    if not image.is_file():
        raise SystemExit(f"yume_single: input image {image} does not exist")
    actions = parse_actions(a.actions)
    ckpt = resolve_ckpt(a.ckpt_dir)
    if a.refine_internvl and not Path(a.refine_internvl).is_dir():
        raise SystemExit(f"yume_single: --refine-internvl {a.refine_internvl} is not a directory")
    out_dir.mkdir(parents=True, exist_ok=True)

    # The demo module writes ./logs and ./outputs at import: keep them inside this run's directory.
    os.chdir(out_dir)
    sys.path.insert(0, str(vendor))
    import webapp_single_gpu as web  # noqa: E402  (vendor module)

    web.CKPT_DIR = str(ckpt)
    web.DEVICE_ID = 0
    if a.dry_check:
        cfg = web.WAN_CONFIGS["ti2v-5B"]
        from transformers import AutoTokenizer
        tok = AutoTokenizer.from_pretrained(str(ckpt / cfg.t5_tokenizer))
        import wan23.modules.attention as att
        print(json.dumps({
            "dry_check": "passed (no generation; GPU code paths not exercised)",
            "checkpoint_dir": str(ckpt), "image_sha256": sha256(image),
            "actions": [f"{m}:{r}" for m, r in actions],
            "config": {"t5": cfg.t5_checkpoint, "vae": cfg.vae_checkpoint, "param_dtype": str(cfg.param_dtype)},
            "t5_tokenizer_vocab": tok.vocab_size,
            "flash_attn_2": att.FLASH_ATTN_2_AVAILABLE, "flash_attn_3": att.FLASH_ATTN_3_AVAILABLE,
            "demo_module": web.__file__,
        }, indent=2, ensure_ascii=False))
        return
    if a.refine_internvl:
        web.INTERNVL_PATH = a.refine_internvl
    print(web.load_wan(), flush=True)
    if a.refine_internvl:
        print(web.load_caption_model(), flush=True)

    wan = web.MODELS.wan_i2v
    vendor_generate = wan.generate
    segment = {"i": 0}

    def seeded_generate(*args, **kw):
        kw["seed"] = a.seed + segment["i"]
        return vendor_generate(*args, **kw)

    wan.generate = seeded_generate

    torch.cuda.reset_peak_memory_stats()
    t_gen = time.time()
    segments = []
    for i, (move, rot) in enumerate(actions):
        segment["i"] = i
        torch.manual_seed(a.seed + i)
        g = web.LongGenArgs(
            prompt=a.prompt, jpg_path=str(image), output_dir=str(out_dir), fps=a.fps,
            sample_steps=a.steps, sample_num=1, frame_zero=a.frame_zero, shift=a.shift,
            seed=a.seed + i, continue_from_last=i > 0, refine_from_image=bool(a.refine_internvl),
            caption_path=None, mode="I2V", resolution=a.resolution,
            memory_optimization=a.memory_opt, vae_memory_optimization=a.vae_memory_opt,
            camera_movement1=move, camera_movement2=rot)
        ts = time.time()
        path, final_prompt = web.long_generate(g)
        named = out_dir / f"segment_{i:02d}_{move.replace('+', '')}_{'none' if rot == '·' else rot}.mp4"
        # long_generate names files by the second; rename at once so two segments never collide
        Path(path).rename(named)
        segments.append({"index": i, "move": move, "rotation": rot, "prompt_used": final_prompt,
                         "seconds": round(time.time() - ts, 1), "path": str(named)})
        print(f"segment {i} {move}:{rot} -> {named} in {segments[-1]['seconds']} s", flush=True)
    gen_seconds = time.time() - t_gen

    final = Path(segments[-1]["path"])
    clip = out_dir / "clip.mp4"
    clip.write_bytes(final.read_bytes())
    for s in segments:
        s["frames"] = count_frames(Path(s["path"]))

    record = {
        "label": "model output",
        "model_id": MODEL_ID,
        "checkpoint_revision": MODEL_REVISION if a.ckpt_dir is None else "unknown (explicit --ckpt-dir)",
        "checkpoint_dir": str(ckpt),
        "licence": LICENCE,
        "interface": "webapp_single_gpu.load_wan + long_generate (headless), YUME clone",
        "vendor_commit": _git_head(vendor),
        "seed": a.seed,
        "prompt": a.prompt,
        "actions": [f"{m}:{r}" for m, r in actions],
        "parameters": {"steps": a.steps, "frame_zero": a.frame_zero, "shift": a.shift, "fps": a.fps,
                       "resolution": a.resolution, "segments": len(actions)},
        "dtype": "bfloat16",
        "offload": {"memory_optimization": a.memory_opt, "vae_memory_optimization": a.vae_memory_opt,
                    "t5": "CPU-resident, moved to GPU for encoding (vendor behaviour)"},
        "caption_refinement": a.refine_internvl or "off",
        "device_name": torch.cuda.get_device_name(0),
        "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES", "unset"),
        "peak_vram_allocated_gb": round(torch.cuda.max_memory_allocated() / 2**30, 2),
        "peak_vram_reserved_gb": round(torch.cuda.max_memory_reserved() / 2**30, 2),
        "peak_vram_scope": "generation loop, resident weights included (counter reset after model load)",
        "generation_seconds": round(gen_seconds, 1),
        "runtime_seconds": round(time.time() - t0, 1),
        "input_image": str(image),
        "input_sha256": sha256(image),
        "segments": segments,
        "clip": str(clip),
        "clip_frames": count_frames(clip),
        "start_utc": start_iso,
        "end_utc": utc_now(),
    }
    (out_dir / "run.json").write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({k: record[k] for k in ("clip", "clip_frames", "peak_vram_allocated_gb",
                                             "generation_seconds", "runtime_seconds")}), flush=True)


def _git_head(repo: Path) -> str:
    head = repo / ".git" / "HEAD"
    try:
        ref = head.read_text().strip()
        if ref.startswith("ref: "):
            return (repo / ".git" / ref[5:]).read_text().strip()
        return ref
    except OSError:
        return "unknown"


if __name__ == "__main__":
    main()
