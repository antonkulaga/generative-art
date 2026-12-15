"""Build a self-contained static viewer site from a navigation graph file.

The graph contract (schema 1) is produced by the navigation build. This module
validates it, copies every referenced image into ``DIR/media`` and writes the
graph, with media paths rewritten, into ``DIR/data.js`` (a script, so the site
also works when opened from ``file://``, where ``fetch`` is refused).
"""

from __future__ import annotations

import json
import re
import shutil
from importlib import resources
from pathlib import Path

STATIC_FILES = ("index.html", "viewer.css", "viewer.js")
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


class GraphError(ValueError):
    """The graph file does not follow the contract; the message says where."""


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(name)).strip("._") or "x"


def validate(graph: object) -> dict:
    """Refuse a graph that breaks the contract, with a message naming the field."""
    if not isinstance(graph, dict):
        raise GraphError("graph must be a JSON object")
    for key in ("nodes", "edges"):
        if key not in graph:
            raise GraphError(f"graph has no '{key}' list")
        if not isinstance(graph[key], list):
            raise GraphError(f"graph '{key}' must be a list")
    ids = []
    for i, node in enumerate(graph["nodes"]):
        if not isinstance(node, dict) or node.get("id") in (None, ""):
            raise GraphError(f"node {i} has no 'id'")
        ids.append(str(node["id"]))
    if len(set(ids)) != len(ids):
        raise GraphError("node ids are not unique")
    known = set(ids)
    for i, edge in enumerate(graph["edges"]):
        if not isinstance(edge, dict):
            raise GraphError(f"edge {i} is not an object")
        for end in ("a", "b"):
            if str(edge.get(end)) not in known:
                raise GraphError(f"edge {i} end '{end}'={edge.get(end)!r} is not a node id")
        if edge.get("source") not in ("model", "curator"):
            raise GraphError(f"edge {i} source must be 'model' or 'curator', got {edge.get('source')!r}")
    return graph


def _resolve(rel: str, roots: list[Path]) -> Path | None:
    p = Path(rel)
    if p.is_absolute():
        return p if p.exists() else None
    for root in roots:
        cand = root / p
        if cand.exists():
            return cand
    return None


def build_site(graph_path: Path, out_dir: Path, outputs_root: Path | None = None) -> dict:
    """Write the site into ``out_dir``; return a summary. Raises GraphError or FileNotFoundError."""
    graph_path = Path(graph_path)
    try:
        graph = json.loads(graph_path.read_text())
    except json.JSONDecodeError as exc:
        raise GraphError(f"{graph_path} is not valid JSON: {exc}") from exc
    validate(graph)

    out_dir = Path(out_dir)
    media = out_dir / "media"
    if media.exists():
        shutil.rmtree(media)
    media.mkdir(parents=True)

    media_root = Path(graph["media_root"]) if graph.get("media_root") else graph_path.parent
    roots = [media_root, graph_path.parent]
    if outputs_root is not None:
        roots.append(Path(outputs_root))

    missing: list[str] = []
    for node in graph["nodes"]:
        rel = node.get("image")
        src = _resolve(rel, roots) if rel else None
        if src is None:
            missing.append(f"{node['id']}: {rel!r}")
            node["src"] = None
            continue
        dest = media / f"{_safe(node['id'])}{src.suffix.lower()}"
        shutil.copy2(src, dest)
        node["src"] = f"media/{dest.name}"

    for i, edge in enumerate(graph["edges"]):
        tr = edge.get("transition") or {"kind": "crossfade", "label": "Baseline crossfade (not generated)", "asset": None}
        edge["transition"] = tr
        if tr.get("kind") == "generated":
            if tr.get("frames_dir"):
                fdir = _resolve(tr["frames_dir"], roots)
                if fdir is None or not fdir.is_dir():
                    missing.append(f"edge {i} frames_dir: {tr['frames_dir']!r}")
                    tr["frames"] = []
                else:
                    frames = sorted(p for p in fdir.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
                    tdir = media / "transitions" / f"e{i:04d}"
                    tdir.mkdir(parents=True)
                    tr["frames"] = []
                    for p in frames:
                        shutil.copy2(p, tdir / p.name)
                        tr["frames"].append(f"media/transitions/{tdir.name}/{p.name}")
            elif tr.get("clip"):
                clip = _resolve(tr["clip"], roots)
                if clip is None:
                    missing.append(f"edge {i} clip: {tr['clip']!r}")
                    tr["clip_src"] = None
                else:
                    dest = media / "transitions" / f"e{i:04d}{clip.suffix.lower()}"
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(clip, dest)
                    tr["clip_src"] = f"media/transitions/{dest.name}"

    if missing:
        raise FileNotFoundError("referenced media not found:\n  " + "\n  ".join(missing))

    static = resources.files("generative_art.navigation.viewer") / "static"
    for name in STATIC_FILES:
        (out_dir / name).write_bytes((static / name).read_bytes())
    payload = json.dumps(graph, ensure_ascii=False, sort_keys=True).replace("</", "<\\/")
    (out_dir / "data.js").write_text(f"window.GRAPH = {payload};\n", encoding="utf-8")
    return {"out": str(out_dir), "nodes": len(graph["nodes"]), "edges": len(graph["edges"])}
