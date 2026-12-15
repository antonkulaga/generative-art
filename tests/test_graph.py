import json

import numpy as np
import pytest

from generative_art.embeddings.encoders import EncoderConfig
from generative_art.navigation.build import build_graph
from generative_art.navigation.graph import (
    cosine_matrix,
    knn_pairs,
    mix,
    neighbours,
    read_curator_edges,
    set_transition,
)
from generative_art.navigation.projection import UMAP_MIN_N, project
from test_archive_manifest import make_images


def vecs(n, d, seed):
    return np.random.default_rng(seed).normal(size=(n, d))


def test_cosine_symmetric_unit_diagonal():
    s = cosine_matrix(vecs(7, 5, 1))
    assert np.array_equal(s, s.T)
    assert np.allclose(np.diag(s), 1.0)


@pytest.mark.parametrize("alpha,which", [(1.0, "d"), (0.0, "s")])
def test_mixture_endpoints_equal_single_encoder_ranking(alpha, which):
    ids = [f"n{i}" for i in range(9)]
    sd, ss = cosine_matrix(vecs(9, 6, 2)), cosine_matrix(vecs(9, 4, 3))
    single = sd if which == "d" else ss
    m = mix(sd, ss, alpha)
    for a in ids:
        assert neighbours(m, ids, a, 4) == neighbours(single, ids, a, 4)
    assert knn_pairs(m, ids, 3) == knn_pairs(single, ids, 3)


def test_knn_edges_are_each_nodes_top_k():
    ids = [f"n{i}" for i in range(8)]
    s = cosine_matrix(vecs(8, 5, 4))
    pairs = knn_pairs(s, ids, 2)
    for i, a in enumerate(ids):
        top = [ids[j] for j in np.argsort(-np.where(np.eye(8, dtype=bool)[i], -9, s[i]))[:2]]
        for b in top:
            assert tuple(sorted((a, b))) in pairs
    assert all(a < b for a, b in pairs)


@pytest.mark.parametrize("n", [5, UMAP_MIN_N + 2])
def test_projection_deterministic_and_normalised(n):
    s = cosine_matrix(vecs(n, 8, 5))
    a, algo_a = project(s, seed=0)
    b, algo_b = project(s, seed=0)
    assert algo_a == algo_b == ("mds" if n < UMAP_MIN_N else "umap")
    assert np.array_equal(a, b)
    assert a.min() >= 0 and a.max() <= 1


def test_projection_edges():
    assert project(np.zeros((0, 0)))[1] == "none"
    xy, algo = project(np.ones((1, 1)))
    assert algo == "fixed" and xy.tolist() == [[0.5, 0.5]]


def _graph(tmp_path, n, curator=None, order=None):
    recs = make_images(tmp_path, n)
    if order is not None:
        recs = [recs[i] for i in order]
    ids = sorted(r["id"] for r in recs)
    cfg = EncoderConfig("x", "model/x", "rev", {"kind": "t"})
    v = {"dinov3": vecs(n, 6, 7), "siglip2": vecs(n, 4, 8)}
    g = build_graph(recs, v, ids, {"dinov3": cfg, "siglip2": cfg}, tmp_path, "M.jsonl", k=2, curator=curator)
    return g


def test_graph_stable_ordering_and_shape(tmp_path):
    g1 = _graph(tmp_path / "a", 6)
    g2 = _graph(tmp_path / "b", 6, order=[5, 3, 1, 0, 2, 4])
    strip = lambda g: json.dumps({k: v for k, v in g.items() if k not in ("created_at", "media_root")}, sort_keys=True)
    assert strip(g1) == strip(g2)
    keys = [(e["source"], {"dinov3": 0, "siglip2": 1, "mix_0.5": 2}[e["method"]], e["a"], e["b"]) for e in g1["edges"]]
    assert keys == sorted(keys)
    assert [n["id"] for n in g1["nodes"]] == sorted(n["id"] for n in g1["nodes"])
    assert set(g1["nodes"][0]["layouts"]) == {"dinov3", "siglip2", "mix_0.5"}
    assert g1["projection"]["algorithm"] == "mds"
    assert all(e["transition"]["kind"] == "crossfade" for e in g1["edges"])


def test_one_image_graph(tmp_path):
    g = _graph(tmp_path, 1)
    assert len(g["nodes"]) == 1 and g["edges"] == []
    assert g["projection"]["algorithm"] == "fixed"


def test_curator_edges_distinct_and_problems_reported(tmp_path):
    p = tmp_path / "cur.jsonl"
    p.write_text('{"a":"r02","b":"r00","note":"same room"}\n{"a":"r00","b":"zz"}\nnot json\n')
    cur, problems = read_curator_edges(p, {"r00", "r01", "r02"})
    assert cur[0]["a"] == "r00" and cur[0]["b"] == "r02" and cur[0]["source"] == "curator"
    assert cur[0]["method"] is None and cur[0]["score"] is None
    assert set(problems) == {"curator edge names unknown id", "malformed curator line"}
    g = _graph(tmp_path, 3, curator=cur)
    assert g["edges"][-1] == cur[0]


def test_set_transition(tmp_path):
    g = _graph(tmp_path, 4)
    e = g["edges"][0]
    t = {"kind": "generated", "model": "m", "clip": "c.mp4", "run_id": "r1"}
    n = set_transition(g, e["b"], e["a"], t)
    assert n >= 1
    assert all(x["transition"] == t for x in g["edges"] if (x["a"], x["b"]) == (e["a"], e["b"]))
    with pytest.raises(KeyError):
        set_transition(g, "nope", "r00", t)
