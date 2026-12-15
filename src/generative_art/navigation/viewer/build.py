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
import tempfile
from importlib import resources
from pathlib import Path

STATIC_FILES = ("index.html", "viewer.css", "viewer.js")
# OFL fonts, each beside its licence; the site loads them from itself, never from a font service
FONT_FILES = ("fonts/README.txt",
              "fonts/ebgaramond/EBGaramond-VF.ttf", "fonts/ebgaramond/OFL.txt",
              "fonts/sourcesans3/SourceSans3-VF.ttf", "fonts/sourcesans3/OFL.txt")
MODES = ("study", "exhibition")
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
MARKER = ".viewer-site"  # written into every site this module builds; an existing OUT is replaced only if it has one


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


def _overlaps(out: Path, root: Path) -> bool:
    """True when out equals root, contains it, or lies inside it."""
    out, root = out.resolve(), root.resolve()
    return out == root or out in root.parents or root in out.parents


def _plan(graph: dict, roots: list[Path]) -> list[tuple[Path, str]]:
    """Resolve every node image and generated transition to (source, site path); refuse anything missing.

    Rewrites the graph in place with the site paths. Copies nothing.
    """
    copies: list[tuple[Path, str]] = []
    problems: list[str] = []
    for node in graph["nodes"]:
        rel = node.get("image")
        src = _resolve(rel, roots) if rel else None
        if src is None or not src.is_file():
            problems.append(f"node {node['id']}: image {rel!r} not found")
            continue
        node["src"] = f"media/{_safe(node['id'])}{src.suffix.lower()}"
        copies.append((src, node["src"]))

    for i, edge in enumerate(graph["edges"]):
        # an edge may carry several prepared passages ("transitions", additive to schema 1);
        # "transition" stays the default and the only one in older files
        passages = edge.get("transitions") or ([edge["transition"]] if edge.get("transition") else [])
        if not passages:
            problems.append(f"edge {i} ({edge['a']} -> {edge['b']}): no transition")
            continue
        edge["transitions"] = passages
        edge["transition"] = passages[0]
        for k, tr in enumerate(passages):
            kind = tr.get("kind")
            if kind == "crossfade":
                continue
            if kind not in ("generated", "computed"):
                problems.append(f"edge {i} ({edge['a']} -> {edge['b']}): unknown transition kind {kind!r}")
                continue
            where = f"edge {i} ({edge['a']} -> {edge['b']}), {kind} passage {k}"
            tag = f"e{i:04d}" if k == 0 else f"e{i:04d}_{k}"
            if tr.get("frames_dir"):
                fdir = _resolve(tr["frames_dir"], roots)
                if fdir is None or not fdir.is_dir():
                    problems.append(f"{where}: frames_dir {tr['frames_dir']!r} not found")
                    continue
                pattern = tr.get("frames_glob") or "*"
                frames = sorted(p for p in fdir.glob(pattern) if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES)
                if not frames:
                    problems.append(f"{where}: frames_dir {tr['frames_dir']!r} holds no PNG/JPG frames matching {pattern!r}")
                    continue
                tr["frames"] = [f"media/transitions/{tag}/{p.name}" for p in frames]
                copies.extend(zip(frames, tr["frames"]))
            elif tr.get("clip"):
                clip = _resolve(tr["clip"], roots)
                if clip is None or not clip.is_file():
                    problems.append(f"{where}: clip {tr['clip']!r} not found")
                    continue
                tr["clip_src"] = f"media/transitions/{tag}{clip.suffix.lower()}"
                copies.append((clip, tr["clip_src"]))
            else:
                problems.append(f"{where}: neither frames_dir nor clip is given")
    if problems:
        raise FileNotFoundError(f"refusing to build, {len(problems)} problem(s):\n  " + "\n  ".join(problems))
    return copies


def build_site(graph_path: Path, out_dir: Path, outputs_root: Path | None = None, mode: str = "study") -> dict:
    """Write the site into ``out_dir``; return a summary. Raises GraphError or FileNotFoundError.

    ``mode`` is the screen the site opens on ("study" or "exhibition"); ``?mode=`` in the URL overrides it.

    Everything is checked before anything is written. The site is assembled in a temporary sibling of
    ``out_dir`` and swapped in only on success, so a failed build leaves the previous site intact.
    Nothing outside ``out_dir`` (and its temporary siblings) is ever deleted.
    """
    graph_path = Path(graph_path)
    try:
        graph = json.loads(graph_path.read_text())
    except json.JSONDecodeError as exc:
        raise GraphError(f"{graph_path} is not valid JSON: {exc}") from exc
    validate(graph)
    if mode not in MODES:
        raise GraphError(f"mode must be one of {', '.join(MODES)}, got {mode!r}")

    out_dir = Path(out_dir)
    media_root = Path(graph["media_root"]) if graph.get("media_root") else graph_path.parent
    roots = [media_root, graph_path.parent]
    if outputs_root is not None:
        roots.append(Path(outputs_root))
    for root in roots:
        if _overlaps(out_dir, root):
            raise GraphError(f"refusing to build into {out_dir}: it overlaps the source directory {root} "
                             "(equal, containing or inside); choose an output directory apart from the sources")

    copies = _plan(graph, roots)
    out_abs = out_dir.resolve()
    inside = sorted(str(src) for src, _ in copies if out_abs == src.resolve() or out_abs in src.resolve().parents)
    if inside:
        raise GraphError(f"refusing to build into {out_dir}: {len(inside)} source file(s) lie inside it, "
                         "and replacing it would delete them:\n  " + "\n  ".join(inside))
    if out_dir.exists():
        if not out_dir.is_dir():
            raise GraphError(f"refusing to build into {out_dir}: it exists and is not a directory")
        if any(out_dir.iterdir()) and not (out_dir / MARKER).is_file():
            raise GraphError(f"refusing to replace {out_dir}: it is not empty and has no {MARKER} marker, "
                             "so it is not a site this viewer built")

    out_dir.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}.building-", dir=out_dir.parent))
    try:
        for src, rel in copies:
            dest = tmp / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
        static = resources.files("generative_art.navigation.viewer") / "static"
        for name in STATIC_FILES:
            (tmp / name).write_bytes((static / name).read_bytes())
        for rel in FONT_FILES:
            dest = tmp / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            src = static
            for part in rel.split("/"):
                src = src / part
            dest.write_bytes(src.read_bytes())
        payload = json.dumps(graph, ensure_ascii=False, sort_keys=True).replace("</", "<\\/")
        (tmp / "data.js").write_text(f"window.GRAPH = {payload};\n", encoding="utf-8")
        # the screen the site opens on, apart from the graph payload so data.js stays the graph alone
        (tmp / "mode.js").write_text(f"window.VIEWER_MODE = {json.dumps(mode)};\n", encoding="utf-8")
        (tmp / MARKER).write_text("built by generative_art.navigation.viewer; replaced whole on rebuild\n")
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    old = None
    if out_dir.exists():
        old = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}.old-", dir=out_dir.parent))
        old.rmdir()
        out_dir.rename(old)
    tmp.rename(out_dir)
    if old is not None:
        shutil.rmtree(old)
    return {"out": str(out_dir), "nodes": len(graph["nodes"]), "edges": len(graph["edges"]), "mode": mode}
