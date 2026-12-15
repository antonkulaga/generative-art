"""Nearest-neighbour contact sheets (model output) for a few anchors, one PNG per method plus a comparison.

    uv run python -m generative_art.embeddings.contact_sheet \
        --manifest PATH [--anchors ID,ID,...] [--n-anchors 4] [--k 3] [--root ROOT]

Neighbours are ranked from cached vectors (the same similarities as the graph). Anchors default to evenly spaced
ids in sorted order. Writes to `<root>/outputs/review/embedding-comparison/`: `nn_<method>.png` and
`nn_comparison.png`. Every sheet is labelled with the models that ran.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from generative_art.archive.manifest import READY, parse_statuses, read_manifest, usable
from generative_art.archive.paths import resolve_root
from generative_art.embeddings.encoders import EncoderConfig, load_vectors
from generative_art.navigation.build import DEFAULT_CONFIGS
from generative_art.navigation.graph import cosine_matrix, mix, neighbours

METHODS = ("dinov3", "siglip2", "mix_0.5")
TW, TH, PAD, LABEL = 240, 192, 8, 34


def _font(size: int = 13):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _tile(path: Path, text: str, border: str) -> Image.Image:
    tile = Image.new("RGB", (TW, TH + LABEL), "white")
    with Image.open(path) as im:
        im = im.convert("RGB")
        im.thumbnail((TW, TH))
        tile.paste(im, ((TW - im.width) // 2, (TH - im.height) // 2))
    d = ImageDraw.Draw(tile)
    d.rectangle([0, 0, TW - 1, TH - 1], outline=border, width=3)
    d.multiline_text((4, TH + 2), text, fill="black", font=_font(12))
    return tile


def rows_for(sim, ids, anchors, k, paths) -> list[list[tuple[Path, str, str]]]:
    rows = []
    for a in anchors:
        row = [(paths[a], f"ANCHOR {a}", "red")]
        for nid, s in neighbours(sim, ids, a, k):
            row.append((paths[nid], f"{nid}\ncos={s:.3f}", "gray"))
        rows.append(row)
    return rows


def render(rows, title: str) -> Image.Image:
    ncol = max(len(r) for r in rows)
    head = 40
    sheet = Image.new("RGB", (PAD + ncol * (TW + PAD), head + len(rows) * (TH + LABEL + PAD)), "white")
    d = ImageDraw.Draw(sheet)
    d.text((PAD, 8), title, fill="black", font=_font(15))
    for r, row in enumerate(rows):
        for c, (p, text, border) in enumerate(row):
            sheet.paste(_tile(p, text, border), (PAD + c * (TW + PAD), head + r * (TH + LABEL + PAD)))
    return sheet


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--anchors", default=None)
    ap.add_argument("--n-anchors", type=int, default=4)
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--root", default=None)
    ap.add_argument("--statuses", default=READY,
                    help="permission statuses that may be processed, comma-separated; `null` = unknown "
                         "(only for the engineering set)")
    ap.add_argument("--dinov3", default=str(DEFAULT_CONFIGS["dinov3"]))
    ap.add_argument("--siglip2", default=str(DEFAULT_CONFIGS["siglip2"]))
    args = ap.parse_args(argv)

    root = resolve_root(args.root)
    records, report = read_manifest(args.manifest, root)
    recs = usable(records, report, parse_statuses(args.statuses))
    print(report.exclusion_summary(), file=sys.stderr)
    cfgs = {"dinov3": EncoderConfig.load(args.dinov3), "siglip2": EncoderConfig.load(args.siglip2)}
    loaded = {m: load_vectors(recs, root, c) for m, c in cfgs.items()}
    ids = sorted(set(loaded["dinov3"][0]) & set(loaded["siglip2"][0]))
    if len(ids) < 2:
        raise SystemExit(f"need at least 2 embedded images, have {len(ids)}")
    vec = {}
    for m, (mids, mat, _) in loaded.items():
        pos = {x: i for i, x in enumerate(mids)}
        vec[m] = mat[[pos[x] for x in ids]]
    sims = {"dinov3": cosine_matrix(vec["dinov3"]), "siglip2": cosine_matrix(vec["siglip2"])}
    sims["mix_0.5"] = mix(sims["dinov3"], sims["siglip2"], 0.5)
    if args.anchors:
        anchors = args.anchors.split(",")
    else:
        idx = np.linspace(0, len(ids) - 1, min(args.n_anchors, len(ids))).round().astype(int)
        anchors = [ids[i] for i in sorted(set(idx.tolist()))]
    paths = {r["id"]: root / r["local_path"] for r in recs}
    k = min(args.k, len(ids) - 1)
    names = {
        "dinov3": f"DINOv3 {cfgs['dinov3'].model_id}@{cfgs['dinov3'].revision[:8]}",
        "siglip2": f"SigLIP2 {cfgs['siglip2'].model_id}@{cfgs['siglip2'].revision[:8]}",
        "mix_0.5": "mix alpha=0.5: 0.5*cos(DINOv3) + 0.5*cos(SigLIP2)",
    }
    out = root / "outputs" / "review" / "embedding-comparison"
    out.mkdir(parents=True, exist_ok=True)
    sheets = {}
    for m in METHODS:
        sheets[m] = render(rows_for(sims[m], ids, anchors, k, paths),
                           f"MODEL OUTPUT - nearest neighbours, {names[m]} (archival frames; red = anchor)")
        sheets[m].save(out / f"nn_{m}.png")
    gap = 24
    w = sum(s.width for s in sheets.values()) + gap * 2
    h = max(s.height for s in sheets.values())
    comp = Image.new("RGB", (w, h), "white")
    x = 0
    for m in METHODS:
        comp.paste(sheets[m], (x, 0))
        x += sheets[m].width + gap
    comp.save(out / "nn_comparison.png")
    (out / "anchors.json").write_text(json.dumps({"anchors": anchors, "k": k, "methods": names}, indent=1) + "\n")
    print(f"wrote {len(METHODS) + 1} sheets to {out} for anchors {anchors}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
