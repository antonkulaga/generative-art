"""Synthetic development fixture: clearly labelled test images and a graph in the contract's shape.

Every image carries the words "SYNTHETIC TEST IMAGE n" and every node's title says synthetic, so a
screenshot made from it can never be mistaken for the archive. Development only.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SIZES = [(800, 600), (600, 800), (1000, 500), (700, 700), (500, 900), (900, 640), (640, 480), (480, 720)]
COLOURS = [(92, 74, 60), (60, 78, 92), (88, 92, 64), (104, 66, 70), (66, 90, 84), (80, 72, 100), (110, 96, 70), (58, 62, 70)]
METHODS = {"dinov3": 1.0, "siglip2": 0.0, "mix_0.5": 0.5}


def _font(size: int):
    for name in ("DejaVuSans-Bold.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def make_image(path: Path, n: int, size: tuple[int, int], colour: tuple[int, int, int]) -> None:
    w, h = size
    im = Image.new("RGB", size, colour)
    d = ImageDraw.Draw(im)
    for k in range(0, max(w, h) * 2, 46):  # diagonal stripes so a crossfade is visible
        d.line([(k, 0), (k - h, h)], fill=tuple(min(255, c + 28) for c in colour), width=14)
    d.ellipse([w * 0.3, h * 0.3, w * 0.7, h * 0.7], outline=(235, 230, 220), width=6)
    f = _font(max(18, w // 18))
    text = f"SYNTHETIC TEST IMAGE {n}"
    tw = d.textlength(text, font=f)
    d.rectangle([0, h / 2 - w / 22, w, h / 2 + w / 22], fill=(20, 20, 20))
    d.text(((w - tw) / 2, h / 2), text, font=f, fill=(250, 250, 250), anchor="lm")
    d.text((12, 10), f"{w}x{h}  development fixture, not archival", font=_font(max(12, w // 50)), fill=(240, 240, 240))
    im.save(path)


def make_fixture(out: Path, n_nodes: int = 8, with_generated: bool = True, clustered: bool = False) -> Path:
    """Write images under out/media and the graph to out/graph.json; return the graph path."""
    out = Path(out)
    media = out / "media"
    media.mkdir(parents=True, exist_ok=True)
    nodes = []
    for i in range(n_nodes):
        n = i + 1
        w, h = SIZES[i % len(SIZES)]
        make_image(media / f"synthetic_{n:02d}.png", n, (w, h), COLOURS[i % len(COLOURS)])
        layouts = {}
        for j, m in enumerate(METHODS):
            a = 2 * math.pi * i / n_nodes + j * 0.9
            r = 0.25 + 0.2 * ((i * (j + 3)) % 5) / 4
            if clustered:  # three tight clusters per method, a worst case for overlapping thumbnails
                c = [(0.2, 0.3), (0.75, 0.25), (0.5, 0.8)][(i + j) % 3]
                layouts[m] = [round(c[0] + 0.03 * math.cos(a * 7), 4), round(c[1] + 0.03 * math.sin(a * 5), 4)]
            else:
                layouts[m] = [round(0.5 + r * math.cos(a), 4), round(0.5 + r * math.sin(a), 4)]
        nodes.append({
            "id": f"synthetic-{n:02d}",
            "title": f"Synthetic test image {n}",
            "creator": None if n == 3 else "Fixture generator",
            "date_or_version": None if n in (3, 5) else "2026 (synthetic)",
            "archive": None if n == 3 else "None: development fixture",
            "record_url": None,
            "rights_label": None if n == 3 else "Synthetic, no rights attached",
            "permission_status": None if n == 3 else "not applicable (synthetic)",
            "required_credit": None if n == 3 else "Synthetic fixture",
            "notes": "Development fixture; not an archival work.",
            "image": f"media/synthetic_{n:02d}.png",
            "width": w, "height": h,
            "layouts": layouts,
        })
    edges = []
    crossfade = {"kind": "crossfade", "label": "Baseline crossfade (not generated)", "asset": None}
    for j, m in enumerate(METHODS):
        for i in range(n_nodes):
            k = (i + 1 + j) % n_nodes
            if k == i:
                continue
            edges.append({"a": nodes[i]["id"], "b": nodes[k]["id"], "source": "model", "method": m,
                          "score": round(0.9 - 0.05 * ((i + j) % 6), 3), "note": None, "transition": dict(crossfade)})
    if n_nodes >= 4:
        edges.append({"a": nodes[0]["id"], "b": nodes[n_nodes // 2]["id"], "source": "curator", "method": None, "score": None,
                      "note": "Synthetic curator link", "transition": dict(crossfade)})
    if with_generated and n_nodes >= 4:
        fdir = media / "frames_synthetic"
        fdir.mkdir(exist_ok=True)
        for f in range(24):
            im = Image.new("RGB", (640, 480), (40 + 6 * f, 50, 90 - 2 * f))
            d = ImageDraw.Draw(im)
            d.text((24, 220), f"SYNTHETIC GENERATED FRAME {f:02d}", font=_font(30), fill=(250, 250, 250))
            im.save(fdir / f"{f:04d}.png")
        edges.append({"a": nodes[1]["id"], "b": nodes[3]["id"], "source": "curator", "method": None, "score": None,
                      "note": "Synthetic generated transition",
                      "transition": {"kind": "generated", "model": "synthetic-frames", "frames_dir": "media/frames_synthetic",
                                     "run_id": "fixture", "label": "Model output: synthetic-frames, run fixture (development fixture)"}})
    graph = {
        "schema": 1,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "manifest": None,
        "media_root": str(out.resolve()),
        "methods": {m: {"model_id": None, "revision": None, "alpha": a} for m, a in METHODS.items()},
        "projection": {"algorithm": "synthetic", "seed": 0},
        "nodes": nodes,
        "edges": edges,
    }
    path = out / "graph.json"
    path.write_text(json.dumps(graph, indent=1))
    return path
