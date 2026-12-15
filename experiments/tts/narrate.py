"""Narrate the spoken column of the pitch scripts with Qwen3-TTS CustomVoice (a stock voice, no cloning).

Reads <repo>/outputs/<concept>/pitch-script.md, takes the "Spoken line" column of its table, writes
<repo>/outputs/narration/<concept>.wav and .txt (exactly the text fed to the model), checks each WAV
(duration, words per second, longest quiet stretch, clipping) and writes outputs/narration/run.json.

--extract-only prints the text and writes the .txt files without loading a model (no GPU needed).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

CONCEPTS = ["between-the-works", "inside-the-image", "what-the-model-forgets"]
MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"
LICENCE = "apache-2.0 (Hugging Face model card metadata of Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice)"
LABEL = "model output (synthetic voice)"


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def spoken_rows(md: str) -> list[str]:
    """The cells of the 'Spoken line' column, in order; refuses when the table or the column is missing."""
    lines = [ln for ln in md.splitlines() if ln.strip().startswith("|")]
    if not lines:
        raise SystemExit("REFUSED: no table in the script")
    header = [c.strip().lower() for c in lines[0].strip().strip("|").split("|")]
    try:
        col = header.index("spoken line")
    except ValueError:
        raise SystemExit(f"REFUSED: no 'Spoken line' column in header {header}")
    rows = []
    for ln in lines[1:]:
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if all(set(c) <= set("-: ") for c in cells):
            continue  # the separator row
        text = cells[col].replace("`", "").strip()
        if text:
            rows.append(text)
    return rows


def segments(rows: list[str]) -> list[str]:
    """Rows joined where a row does not end a sentence (a line ending in ':' or ',' runs into the next)."""
    out: list[str] = []
    carry = ""
    for r in rows:
        carry = f"{carry} {r}".strip()
        if re.search(r"[.!?]$", carry):
            out.append(carry)
            carry = ""
    if carry:
        out.append(carry)
    return out


def check_audio(wav: np.ndarray, sr: int, words: int) -> dict:
    dur = len(wav) / sr
    win = int(0.05 * sr)
    n = len(wav) // win
    rms = np.sqrt(np.mean(wav[: n * win].reshape(n, win).astype(np.float64) ** 2, axis=1) + 1e-20)
    db = 20 * np.log10(rms)
    loud = np.percentile(db, 95)
    thresh = loud - 40.0  # a window 40 dB below the loud windows counts as quiet
    quiet = db < thresh
    longest = run = 0
    for q in quiet:
        run = run + 1 if q else 0
        longest = max(longest, run)
    # Leading/trailing quiet is reported apart from interior quiet.
    lead = int(np.argmax(~quiet)) if (~quiet).any() else n
    trail = int(np.argmax(~quiet[::-1])) if (~quiet).any() else n
    interior = quiet[lead : n - trail]
    longest_int = run = 0
    for q in interior:
        run = run + 1 if q else 0
        longest_int = max(longest_int, run)
    peak = float(np.max(np.abs(wav))) if len(wav) else 0.0
    return {
        "duration_s": round(dur, 2),
        "words": words,
        "words_per_s": round(words / dur, 2) if dur else None,
        "longest_quiet_s": round(longest * 0.05, 2),
        "longest_interior_quiet_s": round(longest_int * 0.05, 2),
        "quiet_threshold_dbfs": round(float(thresh), 1),
        "peak_abs": round(peak, 4),
        "peak_dbfs": round(20 * np.log10(peak + 1e-20), 2),
        "samples_at_or_over_0.999": int(np.sum(np.abs(wav) >= 0.999)),
        "nan_or_inf": int(np.sum(~np.isfinite(wav))),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, type=Path, help="the generative-art clone")
    ap.add_argument("--concepts", nargs="*", default=CONCEPTS)
    ap.add_argument("--speaker", default="Aiden")
    ap.add_argument("--instruct", default="Calm, warm, unhurried documentary narration; clear and measured.")
    ap.add_argument("--dtype", default="float32", choices=["float32", "float16", "bfloat16"])
    ap.add_argument("--pause", type=float, default=0.6, help="seconds of silence between segments")
    ap.add_argument("--seed", type=int, default=1234)
    ap.add_argument("--extract-only", action="store_true")
    ap.add_argument("--text-dir", type=Path, default=None,
                    help="read <text-dir>/<concept>.txt (plain text, split at sentence ends) instead of the pitch scripts")
    ap.add_argument("--out-dir", type=Path, default=None, help="default: <repo>/outputs/narration")
    args = ap.parse_args()

    out_dir = args.out_dir or (args.repo / "outputs" / "narration")
    out_dir.mkdir(parents=True, exist_ok=True)
    texts = {}
    for c in args.concepts:
        if args.text_dir:
            src = args.text_dir / f"{c}.txt"
            if not src.is_file():
                raise SystemExit(f"REFUSED: {src} missing")
            segs = [x.strip() for x in re.split(r"(?<=[.!?])\s+", " ".join(src.read_text().split())) if x.strip()]
        else:
            src = args.repo / "outputs" / c / "pitch-script.md"
            if not src.is_file():
                raise SystemExit(f"REFUSED: {src} missing")
            segs = segments(spoken_rows(src.read_text()))
        if not segs:
            raise SystemExit(f"REFUSED: no text in {src}")
        texts[c] = segs
        (out_dir / f"{c}.fed.txt").write_text("\n".join(segs) + "\n")
        print(f"== {c}: {len(segs)} segments, {sum(len(s.split()) for s in segs)} words")
        for s in segs:
            print("  ", s)
    if args.extract_only:
        return 0

    import torch

    t_start = utc_now()
    t0 = time.time()
    torch.cuda.init()
    torch.zeros(1, device="cuda")
    print("device", torch.cuda.get_device_name(0), "cc", torch.cuda.get_device_capability(0), flush=True)

    from huggingface_hub import snapshot_download
    from qwen_tts import Qwen3TTSModel

    snap = Path(snapshot_download(MODEL_ID, local_files_only=True))
    dtype = getattr(torch, args.dtype)
    attn = "sdpa"
    try:
        model = Qwen3TTSModel.from_pretrained(str(snap), device_map="cuda:0", dtype=dtype, attn_implementation=attn)
    except Exception as e:  # said loudly, and recorded in run.json
        print(f"WARNING: sdpa load failed ({type(e).__name__}: {e}); loading with eager attention", flush=True)
        attn = "eager"
        model = Qwen3TTSModel.from_pretrained(str(snap), device_map="cuda:0", dtype=dtype, attn_implementation=attn)
    speakers = model.get_supported_speakers()
    print("speakers", speakers, flush=True)
    if args.speaker.lower() not in [s.lower() for s in speakers]:
        raise SystemExit(f"REFUSED: speaker {args.speaker} not in {speakers}")
    t_load = time.time() - t0

    results = {}
    for c, segs in texts.items():
        tc = time.time()
        pieces = []
        sr_out = None
        for i, s in enumerate(segs):
            torch.manual_seed(args.seed + i)
            wavs, sr = model.generate_custom_voice(
                text=s, language="English", speaker=args.speaker, instruct=args.instruct
            )
            w = np.asarray(wavs[0], dtype=np.float32).reshape(-1)
            sr_out = sr
            pieces.append(w)
            if i < len(segs) - 1:
                pieces.append(np.zeros(int(args.pause * sr), dtype=np.float32))
            print(f"  {c} seg {i}: {len(w)/sr:.2f}s", flush=True)
        wav = np.concatenate(pieces)
        words = sum(len(s.split()) for s in segs)
        chk = check_audio(wav, sr_out, words)
        sf.write(out_dir / f"{c}.wav", wav, sr_out, subtype="PCM_16")
        chk["sample_rate"] = sr_out
        chk["segments"] = len(segs)
        chk["gen_seconds"] = round(time.time() - tc, 1)
        results[c] = chk
        print(c, json.dumps(chk), flush=True)

    run = {
        "label": LABEL,
        "model_id": MODEL_ID,
        "revision": snap.name,
        "tokenizer_note": "speech tokenizer loaded from the model snapshot's speech_tokenizer folder",
        "licence": LICENCE,
        "package": "qwen-tts " + __import__("importlib.metadata").metadata.version("qwen-tts"),
        "torch": torch.__version__,
        "dtype": args.dtype,
        "attn_implementation": attn,
        "voice": f"stock speaker '{args.speaker}' (no cloning)",
        "instruct": args.instruct,
        "language": "English",
        "seed": args.seed,
        "pause_between_segments_s": args.pause,
        "device": torch.cuda.get_device_name(0),
        "peak_vram_allocated_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2),
        "peak_vram_reserved_gb": round(torch.cuda.max_memory_reserved() / 1e9, 2),
        "load_seconds": round(t_load, 1),
        "runtime_seconds": round(time.time() - t0, 1),
        "job_id": os.environ.get("SLURM_JOB_ID"),
        "utc_start": t_start,
        "utc_end": utc_now(),
        "outputs": results,
        "text_source": str(args.text_dir) if args.text_dir else "the pitch scripts' Spoken line column",
    }
    (out_dir / "run.json").write_text(json.dumps(run, indent=2) + "\n")
    print(json.dumps(run, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
