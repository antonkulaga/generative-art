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
    # every visible card, so a split run shows a process on each card from the first seconds
    _HOLD = [torch.zeros(1, device=f"cuda:{i}") for i in range(torch.cuda.device_count())]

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


def sdpa_attention_factory(attn_dtype: torch.dtype):
    """Stand-in for wan23's flash_attention on cards flash-attn 2 cannot run on (before sm_80).

    Same signature; per sample it keeps the first q_lens/k_lens tokens exactly as the varlen
    flash call does, and runs PyTorch SDPA with autocast off in `attn_dtype` (fp16 or fp32: on
    sm_75 the memory-efficient kernel has no bf16, and the math fallback would materialise a
    heads x L x L score matrix, gigabytes at Yume's sequence lengths).
    """
    import torch.nn.functional as F

    def attention(q, k, v, q_lens=None, k_lens=None, dropout_p=0., softmax_scale=None, q_scale=None,
                  causal=False, window_size=(-1, -1), deterministic=False, dtype=torch.bfloat16,
                  version=None):
        if tuple(window_size) != (-1, -1):
            raise NotImplementedError(f"sdpa fallback: window_size {window_size} not supported")
        out_dtype, b, lq = q.dtype, q.size(0), q.size(1)
        outs = []
        with torch.autocast("cuda", enabled=False):
            for i in range(b):
                nq = int(q_lens[i]) if q_lens is not None else lq
                nk = int(k_lens[i]) if k_lens is not None else k.size(1)
                qi = q[i:i + 1, :nq].to(attn_dtype)
                if q_scale is not None:
                    qi = qi * q_scale
                ki = k[i:i + 1, :nk].to(attn_dtype)
                vi = v[i:i + 1, :nk].to(attn_dtype)
                o = F.scaled_dot_product_attention(qi.transpose(1, 2), ki.transpose(1, 2), vi.transpose(1, 2),
                                                   dropout_p=dropout_p, is_causal=causal, scale=softmax_scale)
                o = o.transpose(1, 2)
                if q_lens is not None and nq < lq:  # varlen flash returns only the valid queries
                    o = torch.cat([o, o.new_zeros(1, lq - nq, *o.shape[2:])], dim=1)
                outs.append(o)
        return torch.cat(outs).to(out_dtype)

    return attention


def load_wan_split(web, dit_cards: list[int], main_card: int, dtype: torch.dtype) -> dict:
    """The vendor's load_wan, but the 30 DiT blocks spread over `dit_cards` instead of one card.

    Everything that is not a block (patch embeddings, text/time embeddings, head, sideblock,
    mask_token) and the VAE stay on `main_card`, the vendor's device. T5 stays on the CPU.
    Each block gets a pre-hook moving its CUDA inputs to its card; inputs passed as keywords
    (the per-token time embedding, context, rope freqs) are moved once per card per forward
    and cached. The head gets a hook moving its inputs back to the main card. `.to()` on the
    transformer and on T5 becomes a no-op, because long_generate calls transformer.to("cuda")
    and text_encoder.model.to("cuda") after every generate, which would undo the split.
    Returns the device map actually used.
    """
    import importlib
    import torch.nn as nn
    web.DEVICE_ID = main_card
    web._ensure_device()
    main = web.MODELS.device
    wan23 = importlib.import_module("wan23")
    t0 = time.time()
    wan = wan23.Yume(config=web.WAN_CONFIGS["ti2v-5B"], checkpoint_dir=web.CKPT_DIR, device_id=main_card,
                     t5_cpu=True)
    print(f"yume_single: Yume constructed on CPU in {time.time() - t0:.0f} s", flush=True)
    tr = wan.model.to(dtype=dtype).eval()
    from wan23.modules.model import WanAttentionBlock
    # as the vendor's load_wan: a fresh sideblock and mask_token (used only with enable_mask)
    tr.sideblock = WanAttentionBlock(tr.dim, tr.ffn_dim, tr.num_heads, tr.window_size, tr.qk_norm,
                                     tr.cross_attn_norm, tr.eps).to(dtype=dtype)
    tr.mask_token = nn.Parameter(torch.zeros(1, 1, tr.dim, dtype=dtype))
    nn.init.normal_(tr.mask_token, std=.02)
    blocks = tr.blocks
    tr.blocks = nn.ModuleList()  # move the rest without the blocks
    tr.to(main)
    tr.blocks = blocks
    per = -(-len(blocks) // len(dit_cards))
    cache: dict = {}
    device_map = {"non_block_modules_and_vae": str(main), "t5": "cpu", "blocks": {}}

    def mv(t, dev, cached):
        if not (torch.is_tensor(t) and t.is_cuda and t.device != dev):
            return t
        if not cached:
            return t.to(dev, non_blocking=True)
        key = (id(t), dev)
        if key not in cache:
            cache[key] = (t, t.to(dev, non_blocking=True))  # keep t alive so its id is not reused
        return cache[key][1]

    for i, blk in enumerate(blocks):
        dev = torch.device(f"cuda:{dit_cards[i // per]}")
        blk.to(dev)
        device_map["blocks"].setdefault(str(dev), []).append(i)

        def pre(mod, args, kwargs, dev=dev):
            return (tuple(mv(a, dev, False) for a in args),
                    {k: mv(v, dev, True) for k, v in kwargs.items()})
        blk.register_forward_pre_hook(pre, with_kwargs=True)

    tr.register_forward_pre_hook(lambda m, a: cache.clear())
    # and after: otherwise the cached copies (the fp32 per-token time embedding above all) stay
    # alive into the VAE decode, which ran out of memory on the main card with them (job 6882892)
    tr.register_forward_hook(lambda m, a, o: cache.clear())
    tr.head.register_forward_pre_hook(lambda m, a: tuple(mv(x, main, False) for x in a))
    for p in wan.vae.model.parameters():
        p.data = p.data.to(dtype)
    wan.vae.model.to(main)
    wan.text_encoder.model.cpu()
    te = wan.text_encoder.model
    te.to = lambda *a, **k: te
    tr.to = lambda *a, **k: tr
    web.MODELS.wan_i2v, web.MODELS.transformer = wan, tr
    web.MODELS.vae, web.MODELS.text_encoder = wan.vae, wan.text_encoder
    web.WAN_READY = True
    device_map["blocks"] = {d: f"{b[0]}-{b[-1]}" for d, b in device_map["blocks"].items()}
    print(f"yume_single: split load done in {time.time() - t0:.0f} s; map {device_map}", flush=True)
    for d in range(torch.cuda.device_count()):
        print(f"  cuda:{d} allocated {torch.cuda.memory_allocated(d) / 2**30:.2f} GiB", flush=True)
    return device_map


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
    ap.add_argument("--dit-cards", default=None,
                    help="split the DiT's 30 blocks over these visible card indices, e.g. '1,2,3'; the rest of "
                         "the DiT and the VAE stay on card 0, T5 on the CPU. Unset: the vendor's one-card load")
    ap.add_argument("--attn-dtype", choices=["fp16", "fp32"], default="fp16",
                    help="dtype of the SDPA fallback used when the card cannot run flash-attn 2 (before sm_80)")
    ap.add_argument("--pad", action="store_true",
                    help="letterbox the input to the target resolution (fit_image, no crop, no stretch) "
                         "before the vendor resize; without it the vendor stretches the image")
    ap.add_argument("--pad-color", default="#ffffff", help="RRGGBB letterbox colour for --pad (default white)")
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
    # The vendor's create_video_from_image stretches any input to HxW (F.interpolate, aspect ignored).
    # --pad letterboxes it to HxW first with the repository's fit_image, so the vendor resize is 1:1.
    model_image, padding = image, None
    if a.pad:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
        try:
            from generative_art.transitions.frames import fit_image
        except ImportError as e:
            raise SystemExit(f"yume_single: --pad needs generative_art.transitions.frames.fit_image: {e}")
        from PIL import Image
        th, tw = (int(v) for v in a.resolution.split("x"))
        color = tuple(int(a.pad_color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        with Image.open(image) as src:
            src_size = src.size
            canvas, box = fit_image(src, tw, th, pad_color=color)
        model_image = out_dir / "input_padded.png"
        canvas.save(model_image)
        padding = {"source_size": list(src_size), "target_size": [tw, th], "pad_color": a.pad_color,
                   "placement": {"left": box.left, "top": box.top, "width": box.width, "height": box.height},
                   "padded_image": str(model_image), "padded_sha256": sha256(model_image)}
        print(f"yume_single: padded {src_size} into {tw}x{th} at {padding['placement']}", flush=True)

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
    attention_impl = "vendor flash_attention (flash-attn)"
    if torch.cuda.get_device_capability(0) < (8, 0):
        import wan23.modules.model as wan_model
        attn_dtype = {"fp16": torch.float16, "fp32": torch.float32}[a.attn_dtype]
        wan_model.flash_attention = sdpa_attention_factory(attn_dtype)
        attention_impl = f"PyTorch SDPA, {a.attn_dtype}, autocast off (flash-attn 2 needs sm_80+)"
        print(f"yume_single: compute capability {torch.cuda.get_device_capability(0)}: {attention_impl}", flush=True)
    device_map = {"all": "cuda:0 (vendor load_wan)", "t5": "CPU, moved to GPU for encoding (vendor)"}
    if a.dit_cards:
        cards = [int(c) for c in a.dit_cards.split(",") if c.strip()]
        if not cards or max(cards) >= torch.cuda.device_count():
            raise SystemExit(f"yume_single: --dit-cards {a.dit_cards} not within {torch.cuda.device_count()} visible cards")
        if a.memory_opt:
            raise SystemExit("yume_single: --memory-opt moves the whole DiT to one device; refusing it with --dit-cards")
        device_map = load_wan_split(web, cards, 0, web.DTYPE)
    else:
        print(web.load_wan(), flush=True)

    step_times: list[float] = []
    _st = {}
    def _t_pre(m, a_):
        torch.cuda.synchronize(); _st["t"] = time.time()
    def _t_post(m, a_, o):
        torch.cuda.synchronize(); step_times.append(time.time() - _st["t"])
        print(f"  DiT forward {len(step_times)}: {step_times[-1]:.1f} s", flush=True)
        if a.dit_cards:
            torch.cuda.empty_cache()  # hand the freed cache back before the VAE decode on the main card
    web.MODELS.transformer.register_forward_pre_hook(_t_pre)
    web.MODELS.transformer.register_forward_hook(_t_post)
    if a.refine_internvl:
        print(web.load_caption_model(), flush=True)

    wan = web.MODELS.wan_i2v
    vendor_generate = wan.generate
    segment = {"i": 0}

    def seeded_generate(*args, **kw):
        kw["seed"] = a.seed + segment["i"]
        return vendor_generate(*args, **kw)

    wan.generate = seeded_generate

    for d in range(torch.cuda.device_count()):
        torch.cuda.reset_peak_memory_stats(d)
    t_gen = time.time()
    segments = []
    for i, (move, rot) in enumerate(actions):
        segment["i"] = i
        torch.manual_seed(a.seed + i)
        g = web.LongGenArgs(
            prompt=a.prompt, jpg_path=str(model_image), output_dir=str(out_dir), fps=a.fps,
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
        "dtype": str(web.DTYPE).replace("torch.", ""),
        "attention": attention_impl,
        "device_map": device_map,
        "offload": {"memory_optimization": a.memory_opt, "vae_memory_optimization": a.vae_memory_opt,
                    "t5": "CPU-resident and encodes on the CPU" if a.dit_cards
                    else "CPU-resident, moved to GPU for encoding (vendor behaviour)"},
        "caption_refinement": a.refine_internvl or "off",
        "device_name": torch.cuda.get_device_name(0),
        "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES", "unset"),
        "peak_vram_allocated_gb": {f"cuda:{d}": round(torch.cuda.max_memory_allocated(d) / 2**30, 2)
                                   for d in range(torch.cuda.device_count())},
        "peak_vram_reserved_gb": {f"cuda:{d}": round(torch.cuda.max_memory_reserved(d) / 2**30, 2)
                                  for d in range(torch.cuda.device_count())},
        "peak_vram_scope": "torch counters per visible card, generation loop, resident weights included "
                           "(reset after model load); nvidia_smi_memory.csv samples the whole job",
        "dit_forward_seconds": [round(t, 1) for t in step_times],
        "generation_seconds": round(gen_seconds, 1),
        "runtime_seconds": round(time.time() - t0, 1),
        "input_image": str(image),
        "input_sha256": sha256(image),
        "input_fit": padding or "none: the vendor stretches the input to the target size, aspect ratio not kept",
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
