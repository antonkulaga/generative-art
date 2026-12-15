"""Similarity graph over the archive: per-encoder cosine, score mixtures, k-NN model edges, curator edges.

Similarities are computed in each encoder's own space; a mixture is `alpha*cos_dino + (1-alpha)*cos_siglip` on the
similarity matrices, never an average of raw vectors. Ids are always sorted; edges are emitted sorted by
(source, method, a, b), with a < b.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

BASELINE_TRANSITION = {"kind": "crossfade", "label": "Baseline crossfade (not generated)", "asset": None}
METHOD_ORDER = {"dinov3": 0, "siglip2": 1, "mix_0.5": 2}


def cosine_matrix(vectors: np.ndarray) -> np.ndarray:
    """Cosine similarity matrix (symmetric by construction)."""
    v = np.asarray(vectors, dtype=np.float64)
    if v.shape[0] == 0:
        return np.zeros((0, 0))
    n = np.linalg.norm(v, axis=1, keepdims=True)
    n[n == 0] = 1.0
    u = v / n
    s = u @ u.T
    return (s + s.T) / 2.0


def mix(sim_dino: np.ndarray, sim_siglip: np.ndarray, alpha: float) -> np.ndarray:
    return alpha * sim_dino + (1.0 - alpha) * sim_siglip


def knn_pairs(sim: np.ndarray, ids: list[str], k: int) -> dict[tuple[str, str], float]:
    """Union of each node's top-k neighbours (ties broken by id), as sorted (a<b) pairs -> score."""
    out: dict[tuple[str, str], float] = {}
    n = len(ids)
    for i in range(n):
        order = sorted((j for j in range(n) if j != i), key=lambda j: (-sim[i, j], ids[j]))
        for j in order[:k]:
            a, b = sorted((ids[i], ids[j]))
            out[(a, b)] = float(sim[i, j])
    return out


def neighbours(sim: np.ndarray, ids: list[str], anchor: str, k: int) -> list[tuple[str, float]]:
    i = ids.index(anchor)
    order = sorted((j for j in range(len(ids)) if j != i), key=lambda j: (-sim[i, j], ids[j]))
    return [(ids[j], float(sim[i, j])) for j in order[:k]]


def read_curator_edges(path: str | Path | None, known_ids: set[str]) -> tuple[list[dict], dict[str, list[str]]]:
    """Curator edges from JSONL lines `{"a","b","note"}`. Problems are returned by reason, not dropped silently."""
    problems: dict[str, list[str]] = {}
    if path is None:
        return [], problems
    edges = {}
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            d = json.loads(line)
            a, b = d["a"], d["b"]
        except (json.JSONDecodeError, KeyError, TypeError):
            problems.setdefault("malformed curator line", []).append(f"line {n}")
            continue
        if a not in known_ids or b not in known_ids:
            problems.setdefault("curator edge names unknown id", []).append(f"line {n}")
            continue
        if a == b:
            problems.setdefault("curator self-edge", []).append(f"line {n}")
            continue
        a, b = sorted((a, b))
        edges[(a, b)] = d.get("note")
    return [
        {"a": a, "b": b, "source": "curator", "method": None, "score": None, "note": note,
         "transition": dict(BASELINE_TRANSITION)}
        for (a, b), note in sorted(edges.items())
    ], problems


def model_edges(sims: dict[str, np.ndarray], ids: list[str], k: int) -> list[dict]:
    edges = []
    for method in sorted(sims, key=lambda m: (METHOD_ORDER.get(m, 99), m)):
        for (a, b), score in sorted(knn_pairs(sims[method], ids, k).items()):
            edges.append({"a": a, "b": b, "source": "model", "method": method, "score": round(score, 6),
                          "note": None, "transition": dict(BASELINE_TRANSITION)})
    return edges


def set_transition(graph: dict, a: str, b: str, transition: dict, method: str | None = "__all__") -> int:
    """Attach a transition to the edge(s) between a and b (any method unless one is named). Returns how many
    edges changed; raises KeyError when none exists."""
    a, b = sorted((a, b))
    n = 0
    for e in graph["edges"]:
        if e["a"] == a and e["b"] == b and (method == "__all__" or e["method"] == method):
            e["transition"] = transition
            n += 1
    if n == 0:
        raise KeyError(f"no edge {a} -- {b}")
    return n


PASSAGE_KINDS = ("computed", "generated")


def attach_passage(graph: dict, a: str, b: str, passage: dict) -> int:
    """Append a prepared passage to every edge (each method's and the curator's) between a and b.

    The edge keeps `transition` as its default (the first passage) and gains `transitions`, the list, which is
    additive to schema 1. A passage equal to one already there is not added twice. Returns how many edges
    changed; raises KeyError when the pair has no edge and ValueError for a kind that is not computed/generated.
    """
    if passage.get("kind") not in PASSAGE_KINDS:
        raise ValueError(f"passage kind must be one of {PASSAGE_KINDS}, got {passage.get('kind')!r}")
    # the work the frames start from: edges store their ends sorted, a passage's frames run from `a` as given
    passage = {**passage, "start": passage.get("start") or a}
    if passage["start"] not in (a, b):
        raise ValueError(f"passage start {passage['start']!r} is neither {a!r} nor {b!r}")
    a, b = sorted((a, b))
    n = 0
    for e in graph["edges"]:
        if (e["a"], e["b"]) != (a, b):
            continue
        lst = e.get("transitions") or [e.get("transition") or dict(BASELINE_TRANSITION)]
        if passage not in lst:
            lst.append(dict(passage))
        e["transitions"] = lst
        e["transition"] = lst[0]
        n += 1
    if n == 0:
        raise KeyError(f"no edge {a} -- {b}")
    return n


def prepared_passages(graph: dict) -> dict[tuple[str, str], list[dict]]:
    """Every computed/generated passage in a graph, by sorted pair, in first-seen order, without duplicates."""
    out: dict[tuple[str, str], list[dict]] = {}
    for e in graph.get("edges", []):
        for t in e.get("transitions") or [e.get("transition") or {}]:
            if t.get("kind") in PASSAGE_KINDS:
                lst = out.setdefault(tuple(sorted((e["a"], e["b"]))), [])
                if t not in lst:
                    lst.append(t)
    return out


def carry_passages(old: dict, new: dict) -> tuple[int, list[tuple[str, str]]]:
    """Re-attach the old graph's prepared passages to the new graph. Returns (passages kept, pairs dropped
    because the new graph has no edge between them)."""
    kept, dropped = 0, []
    for (a, b), passages in sorted(prepared_passages(old).items()):
        try:
            for p in passages:
                attach_passage(new, a, b, p)
                kept += 1
        except KeyError:
            dropped.append((a, b))
    return kept, dropped
