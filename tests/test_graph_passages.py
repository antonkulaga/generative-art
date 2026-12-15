"""Prepared passages on the graph: attach, refuse, carry over a rebuild."""

import copy
import json
from pathlib import Path

import pytest

from generative_art.navigation.build import main
from generative_art.navigation.graph import attach_passage, carry_passages, prepared_passages
from generative_art.navigation.viewer.fixture import make_fixture


@pytest.fixture
def graph_path(tmp_path: Path) -> Path:
    return make_fixture(tmp_path / "fx", with_generated=False)


def pair_with_most_edges(g):
    from collections import Counter
    c = Counter(tuple(sorted((e["a"], e["b"]))) for e in g["edges"])
    return c.most_common(1)[0][0]


def frames(tmp_path: Path, n=5) -> Path:
    d = tmp_path / "warp"
    d.mkdir()
    for k in range(n):
        (d / f"frame_{k:03d}.png").write_bytes((Path(__file__)).read_bytes()[:10])  # content is not read
    (d / "matches.png").write_bytes(b"x")  # not a frame: excluded by the glob
    return d


def test_attach_reaches_every_edge_of_the_pair_and_only_those(graph_path: Path):
    g = json.loads(graph_path.read_text())
    a, b = pair_with_most_edges(g)
    p = {"kind": "computed", "method": "warp", "label": "Computed (not generated)", "frames_dir": "/x"}
    n = attach_passage(g, b, a, p)  # order of the ends does not matter for which edges; it is the passage's start
    q = {**p, "start": b}
    changed = {i for i, e in enumerate(g["edges"]) if q in (e.get("transitions") or [])}
    pair = {i for i, e in enumerate(g["edges"]) if {e["a"], e["b"]} == {a, b}}
    assert changed == pair and n == len(pair)
    for i in pair:
        assert g["edges"][i]["transition"]["kind"] == "crossfade"  # the default stays first
    attach_passage(g, b, a, p)
    assert all(g["edges"][i]["transitions"].count(q) == 1 for i in pair)
    with pytest.raises(KeyError):
        attach_passage(g, a, a + "-nope", p)
    with pytest.raises(ValueError):
        attach_passage(g, a, b, {"kind": "crossfade"})


def test_rebuild_carries_passages_and_names_what_it_drops(graph_path: Path):
    g = json.loads(graph_path.read_text())
    fresh = copy.deepcopy(g)
    a, b = pair_with_most_edges(g)
    p = {"kind": "generated", "model": "m", "label": "Model output", "frames_dir": "/x"}
    attach_passage(g, a, b, p)
    kept, dropped = carry_passages(g, fresh)
    assert dropped == [] and kept == 1
    assert prepared_passages(fresh) == prepared_passages(g) == {(a, b): [{**p, "start": a}]}
    gone = copy.deepcopy(fresh)
    gone["edges"] = [e for e in gone["edges"] if {e["a"], e["b"]} != {a, b}]
    for e in gone["edges"]:
        e.pop("transitions", None)
    assert carry_passages(g, gone) == (0, [(a, b)])


def test_attach_cli_writes_and_refuses(graph_path: Path, tmp_path: Path, capsys):
    a, b = pair_with_most_edges(json.loads(graph_path.read_text()))
    d = frames(tmp_path)
    before = graph_path.read_text()
    empty = tmp_path / "empty"
    empty.mkdir()
    for bad in (empty, tmp_path / "missing"):
        assert main(["attach", "--graph", str(graph_path), "--a", a, "--b", b, "--kind", "computed",
                     "--frames-dir", str(bad), "--label", "L"]) == 2
    assert main(["attach", "--graph", str(graph_path), "--a", a, "--b", "nope", "--kind", "computed",
                 "--frames-dir", str(d), "--frames-glob", "frame_*.png", "--label", "L"]) == 2
    assert graph_path.read_text() == before
    assert main(["attach", "--graph", str(graph_path), "--a", a, "--b", b, "--kind", "computed", "--method", "warp",
                 "--frames-dir", str(d), "--frames-glob", "frame_*.png", "--label", "L", "--run-id", "r1"]) == 0
    got = prepared_passages(json.loads(graph_path.read_text()))[tuple(sorted((a, b)))]
    assert [(t["kind"], t["n_frames"], t["frames_glob"], t["run_id"]) for t in got] == [("computed", 5, "frame_*.png", "r1")]


def test_attach_default_takes_only_numbered_frames(graph_path: Path, tmp_path: Path):
    """A run folder holds its contact sheet and match picture beside the frames; by default only frame_* files are
    frames ("contact_sheet.png" sorts before "frame_0000.png" and once became the passage's first frame)."""
    from PIL import Image

    a, b = pair_with_most_edges(json.loads(graph_path.read_text()))
    d = frames(tmp_path)
    n = len([p for p in d.iterdir() if p.name.startswith("frame_")])
    for extra in ("contact_sheet.png", "matches.png"):
        Image.new("RGB", (4, 4)).save(d / extra)
    assert main(["attach", "--graph", str(graph_path), "--a", a, "--b", b, "--kind", "computed",
                 "--frames-dir", str(d), "--label", "L", "--run-id", "r2"]) == 0
    got = prepared_passages(json.loads(graph_path.read_text()))[tuple(sorted((a, b)))]
    assert [t["n_frames"] for t in got if t["run_id"] == "r2"] == [n]


def test_attach_records_the_start_work_and_refuses_a_stranger(graph_path: Path):
    from generative_art.navigation.graph import attach_passage

    g = json.loads(graph_path.read_text())
    a, b = pair_with_most_edges(g)
    hi, lo = max(a, b), min(a, b)
    attach_passage(g, hi, lo, {"kind": "computed", "frames_dir": "x", "run_id": "s"})
    got = prepared_passages(g)[(lo, hi)]
    assert [t["start"] for t in got if t["run_id"] == "s"] == [hi]
    import pytest as _pt
    with _pt.raises(ValueError):
        attach_passage(g, a, b, {"kind": "computed", "frames_dir": "x", "start": "nobody"})
