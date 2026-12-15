"""Build the navigation graph JSON the viewer reads (schema 1), and attach prepared passages to it.

    uv run python -m generative_art.navigation.build attach --graph G --a ID --b ID --kind computed|generated \
        --frames-dir DIR --label TEXT [--method M] [--model M] [--run-id R] [--frames-glob 'frame_*']

appends a computed or generated passage to every edge of the pair (edge["transitions"], additive to schema 1).
A rebuild of the graph carries the attached passages over from the existing output file, and says loudly which
it had to drop because their pair no longer has an edge.

    uv run python -m generative_art.navigation.build --manifest PATH --out cache/navigation/graph.json \
        [--curator-edges PATH] [--k 3] [--root ROOT] [--dinov3 CONFIG] [--siglip2 CONFIG]

Reads cached embeddings only (run `generative_art.embeddings.extract` first for both encoders); a record without
a cached vector for either encoder is reported and left out of the graph, loudly. `--out` relative paths resolve
under the root. `media_root` is `<root>/data/media`; each node's `image` is relative to it.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from generative_art.archive.manifest import READY, parse_statuses, read_manifest, resolve_local, usable
from generative_art.archive.paths import resolve_root, repo_root_of_package
from generative_art.embeddings.encoders import EncoderConfig, load_vectors
from generative_art.navigation.graph import (
    attach_passage,
    carry_passages,
    cosine_matrix,
    mix,
    model_edges,
    read_curator_edges,
)
from generative_art.navigation.projection import project

NODE_FIELDS = ("id", "title", "creator", "date_or_version", "archive", "record_url", "rights_label",
               "permission_status", "required_credit", "notes")
DEFAULT_CONFIGS = {
    "dinov3": repo_root_of_package() / "configs" / "encoders" / "dinov3_vitl16.toml",
    "siglip2": repo_root_of_package() / "configs" / "encoders" / "siglip2_base_naflex.toml",
}


def build_graph(records: list[dict], vectors: dict[str, np.ndarray], ids: list[str], cfgs: dict[str, EncoderConfig],
                root: Path, manifest: str, k: int = 3, curator: list[dict] | None = None, seed: int = 0) -> dict:
    """Pure assembly from vectors (rows aligned with sorted `ids`)."""
    assert ids == sorted(ids)
    # rounded once, here: the links, the stored tables and a viewer recomputing links all rank the same numbers
    sims = {m: np.round(cosine_matrix(vectors[m]), 4) for m in ("dinov3", "siglip2")}
    if ids:
        sims["mix_0.5"] = mix(sims["dinov3"], sims["siglip2"], 0.5)
    else:
        sims["mix_0.5"] = np.zeros((0, 0))
    layouts, algos = {}, set()
    for m in ("dinov3", "siglip2", "mix_0.5"):
        xy, algo = project(sims[m], seed=seed)
        layouts[m] = xy
        algos.add(algo)
    media_root = (root / "data" / "media").resolve()
    by_id = {r["id"]: r for r in records}
    nodes = []
    for i, nid in enumerate(ids):
        r = by_id[nid]
        img = resolve_local(r, root).resolve()
        node = {f: r[f] for f in NODE_FIELDS}
        node["image"] = str(img.relative_to(media_root))
        node["width"], node["height"] = r["width"], r["height"]
        node["layouts"] = {m: [round(float(layouts[m][i, 0]), 6), round(float(layouts[m][i, 1]), 6)]
                           for m in ("dinov3", "siglip2", "mix_0.5")}
        nodes.append(node)
    return {
        "schema": 1,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "manifest": str(manifest),
        "media_root": str(media_root),
        "methods": {
            "dinov3": {"model_id": cfgs["dinov3"].model_id, "revision": cfgs["dinov3"].revision, "alpha": 1.0},
            "siglip2": {"model_id": cfgs["siglip2"].model_id, "revision": cfgs["siglip2"].revision, "alpha": 0.0},
            "mix_0.5": {"alpha": 0.5},
        },
        "projection": {"algorithm": "|".join(sorted(algos)), "seed": seed},
        "nodes": nodes,
        "edges": model_edges(sims, ids, k) + list(curator or []),
        # the full per-encoder cosine tables over the sorted ids, so a viewer can recompute links for any balance
        "similarity": {
            "ids": list(ids),
            "k": k,
            "decimals": 4,
            "dinov3": np.round(sims["dinov3"], 4).tolist(),
            "siglip2": np.round(sims["siglip2"], 4).tolist(),
        },
    }


IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


def attach_main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m generative_art.navigation.build attach")
    ap.add_argument("--graph", required=True, type=Path)
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--kind", required=True, choices=("computed", "generated"))
    ap.add_argument("--frames-dir", required=True, type=Path)
    ap.add_argument("--frames-glob", default="frame_*",
                    help="which files in the folder are frames (default frame_*: a run folder also holds its contact "
                         "sheet and match picture, which must not become frames)")
    ap.add_argument("--label", required=True)
    ap.add_argument("--method", default=None, help="the algorithm of a computed passage")
    ap.add_argument("--model", default=None, help="the model of a generated passage, with its revision")
    ap.add_argument("--run-id", default=None)
    args = ap.parse_args(argv)
    fdir = args.frames_dir.resolve()
    frames = sorted(p for p in fdir.glob(args.frames_glob) if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES) \
        if fdir.is_dir() else []
    if not frames:
        print(f"refused: no frames matching {args.frames_glob!r} in {fdir}", file=sys.stderr)
        return 2
    graph = json.loads(args.graph.read_text(encoding="utf-8"))
    passage = {"kind": args.kind, "label": args.label, "frames_dir": str(fdir), "frames_glob": args.frames_glob,
               "n_frames": len(frames), "run_id": args.run_id}
    if args.kind == "computed":
        passage["method"] = args.method
    else:
        passage["model"] = args.model
    try:
        n = attach_passage(graph, args.a, args.b, passage)
    except (KeyError, ValueError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    args.graph.write_text(json.dumps(graph, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"attached {args.kind} passage ({len(frames)} frames) to {n} edge(s) {args.a} -- {args.b} in {args.graph}")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "attach":
        return attach_main(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", default="cache/navigation/graph.json")
    ap.add_argument("--curator-edges", default=None)
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--root", default=None)
    ap.add_argument("--statuses", default=READY,
                    help="permission statuses that may be processed, comma-separated; `null` = unknown "
                         "(only for the engineering set)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--dinov3", default=str(DEFAULT_CONFIGS["dinov3"]))
    ap.add_argument("--siglip2", default=str(DEFAULT_CONFIGS["siglip2"]))
    args = ap.parse_args(argv)

    root = resolve_root(args.root)
    records, report = read_manifest(args.manifest, root)
    print(report.summary(), file=sys.stderr)
    recs = usable(records, report, parse_statuses(args.statuses))
    print(report.exclusion_summary(), file=sys.stderr)
    cfgs = {"dinov3": EncoderConfig.load(args.dinov3), "siglip2": EncoderConfig.load(args.siglip2)}
    loaded = {m: load_vectors(recs, root, c) for m, c in cfgs.items()}
    have = set(loaded["dinov3"][0]) & set(loaded["siglip2"][0])
    missing = sorted({r["id"] for r in recs} - have)
    if missing:
        print(f"NOT IN GRAPH, no cached vector for one encoder: {len(missing)} ({', '.join(missing[:5])})",
              file=sys.stderr)
    if missing:
        print("refusing to build a graph that silently lacks usable records; run extract for both encoders",
              file=sys.stderr)
        return 2
    ids = sorted(have)
    assert ids == sorted(r["id"] for r in recs), "graph node ids differ from the usable set"
    vectors = {}
    for m, (mids, mat, _) in loaded.items():
        pos = {x: i for i, x in enumerate(mids)}
        vectors[m] = mat[[pos[x] for x in ids]] if ids else np.zeros((0, 0))
    curator, problems = read_curator_edges(args.curator_edges, set(ids))
    for reason in sorted(problems):
        print(f"curator edges: {reason}: {len(problems[reason])} ({', '.join(problems[reason][:5])})",
              file=sys.stderr)
    graph = build_graph(recs, vectors, ids, cfgs, root, args.manifest, args.k, curator, args.seed)
    assert [n["id"] for n in graph["nodes"]] == sorted(r["id"] for r in recs)
    out = Path(args.out)
    if not out.is_absolute():
        out = root / out
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        try:
            old = json.loads(out.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            print(f"WARNING: existing {out} is not valid JSON; any passages attached to it are NOT carried over",
                  file=sys.stderr)
        else:
            kept, dropped = carry_passages(old, graph)
            if kept:
                print(f"carried {kept} attached passage(s) over from the previous {out.name}", file=sys.stderr)
            if dropped:
                print(f"DROPPED attached passages for {len(dropped)} pair(s) that no longer have an edge: "
                      + ", ".join(f"{a} -- {b}" for a, b in dropped), file=sys.stderr)
    out.write_text(json.dumps(graph, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    n_model = sum(e["source"] == "model" for e in graph["edges"])
    print(f"wrote {out}: nodes={len(graph['nodes'])} model_edges={n_model} curator_edges={len(curator)} "
          f"projection={graph['projection']['algorithm']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
