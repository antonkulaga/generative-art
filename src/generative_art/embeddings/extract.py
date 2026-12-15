"""Extract embeddings for every usable record of a manifest into the cache.

    uv run python -m generative_art.embeddings.extract --manifest PATH --encoder configs/encoders/X.toml \
        --device cpu [--root ROOT]

Records whose file is missing or whose sha256 differs are reported and not embedded. Already cached vectors are
not recomputed. Prints images computed, cache hits, and seconds per computed image.
"""

from __future__ import annotations

import argparse
import os
import sys
import time

from PIL import Image

from generative_art.archive.manifest import READY, parse_statuses, read_manifest, resolve_local, usable
from generative_art.archive.paths import resolve_root
from generative_art.embeddings.encoders import EmbeddingCache, Encoder, EncoderConfig


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--encoder", required=True)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--root", default=None)
    ap.add_argument("--statuses", default=READY,
                    help="permission statuses that may be processed, comma-separated; `null` = unknown "
                         "(only for the engineering set)")
    ap.add_argument("--threads", type=int, default=int(os.environ.get("OMP_NUM_THREADS", "4")))
    args = ap.parse_args(argv)

    import torch

    torch.set_num_threads(args.threads)
    root = resolve_root(args.root)
    cfg = EncoderConfig.load(args.encoder)
    records, report = read_manifest(args.manifest, root)
    print(report.summary(), file=sys.stderr)
    todo = usable(records, report, parse_statuses(args.statuses))
    print(report.exclusion_summary(), file=sys.stderr)
    enc = Encoder(cfg, args.device)
    cache = EmbeddingCache(root, cfg)
    t_load = 0.0
    if any(cache.get(r["sha256"]) is None for r in todo):
        t0 = time.perf_counter()
        enc._load()
        t_load = time.perf_counter() - t0
    t_compute = 0.0
    for rec in todo:
        def compute(rec=rec):
            with Image.open(resolve_local(rec, root)) as im:
                return enc.encode(im)
        t0 = time.perf_counter()
        before = cache.computed
        cache.get_or_compute(rec["sha256"], compute)
        if cache.computed > before:
            t_compute += time.perf_counter() - t0
    per = (t_compute / cache.computed) if cache.computed else float("nan")
    print(
        f"{cfg.name} {cfg.model_id}@{cfg.revision} device={args.device}: computed={cache.computed} "
        f"cached={cache.hits} skipped={len(records) - len(todo)} sec_per_computed_image={per:.3f} "
        f"model_load_sec={t_load:.1f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
