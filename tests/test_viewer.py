"""The viewer build on a synthetic fixture written at test time."""

import json
from pathlib import Path

import pytest

from generative_art.navigation.viewer import GraphError, build_site
from generative_art.navigation.viewer.__main__ import main
from generative_art.navigation.viewer.fixture import make_fixture


def embedded(site: Path) -> dict:
    text = (site / "data.js").read_text()
    prefix = "window.GRAPH = "
    assert text.startswith(prefix)
    return json.loads(text[len(prefix):].rstrip().rstrip(";").replace("<\\/", "</"))


def edge_key(e: dict) -> tuple:
    return (e["a"], e["b"], e["source"], e["method"], e["score"])


@pytest.fixture
def fixture_graph(tmp_path: Path) -> Path:
    return make_fixture(tmp_path / "fx")


def test_build_embeds_every_node_and_edge_and_copies_images(fixture_graph: Path, tmp_path: Path):
    site = tmp_path / "site"
    build_site(fixture_graph, site)
    src = json.loads(fixture_graph.read_text())
    data = embedded(site)
    assert (site / "index.html").is_file() and (site / "viewer.js").is_file()
    assert {n["id"] for n in data["nodes"]} == {n["id"] for n in src["nodes"]}
    assert {edge_key(e) for e in data["edges"]} == {edge_key(e) for e in src["edges"]}
    for n in data["nodes"]:
        copied = site / n["src"]
        assert copied.is_file()
        assert copied.read_bytes() == (Path(src["media_root"]) / n["image"]).read_bytes()
    gen = [e for e in data["edges"] if e["transition"]["kind"] == "generated"]
    assert gen, "the fixture carries a generated transition"
    frames_src = sorted((Path(src["media_root"]) / gen[0]["transition"]["frames_dir"]).iterdir())
    assert [Path(f).name for f in gen[0]["transition"]["frames"]] == [p.name for p in frames_src]
    assert all((site / f).is_file() for f in gen[0]["transition"]["frames"])


def test_null_metadata_is_kept_null_and_the_page_says_unknown(fixture_graph: Path, tmp_path: Path):
    site = tmp_path / "site"
    build_site(fixture_graph, site)
    nulls = [n for n in embedded(site)["nodes"] if n["creator"] is None]
    assert nulls, "the fixture has a node with null creator"
    js = (site / "viewer.js").read_text()
    assert 'var UNKNOWN = "unknown"' in js


def test_empty_and_single_node_graphs_build(tmp_path: Path):
    empty = tmp_path / "empty.json"
    empty.write_text(json.dumps({"schema": 1, "methods": {}, "nodes": [], "edges": [], "media_root": str(tmp_path)}))
    assert build_site(empty, tmp_path / "s0")["nodes"] == 0
    fx = make_fixture(tmp_path / "fx", n_nodes=1, with_generated=False)
    g = json.loads(fx.read_text())
    assert len(g["nodes"]) == 1 and g["edges"] == []
    build_site(fx, tmp_path / "s1")
    assert {n["id"] for n in embedded(tmp_path / "s1")["nodes"]} == {g["nodes"][0]["id"]}


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda g: g.pop("nodes"), "no 'nodes'"),
        (lambda g: g.pop("edges"), "no 'edges'"),
        (lambda g: g["edges"].append({"a": "nope", "b": g["nodes"][0]["id"], "source": "model"}), "is not a node id"),
        (lambda g: g["edges"].__setitem__(0, {**g["edges"][0], "source": "guess"}), "source must be"),
    ],
)
def test_malformed_graph_is_refused(fixture_graph: Path, tmp_path: Path, mutate, message, capsys):
    g = json.loads(fixture_graph.read_text())
    mutate(g)
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(g))
    with pytest.raises(GraphError, match=message):
        build_site(bad, tmp_path / "site")
    assert not (tmp_path / "site" / "index.html").exists()
    assert main(["build", "--graph", str(bad), "--out", str(tmp_path / "site2")]) == 2
    assert "refused" in capsys.readouterr().err


def test_missing_image_is_refused_not_skipped(fixture_graph: Path, tmp_path: Path):
    g = json.loads(fixture_graph.read_text())
    g["nodes"][0]["image"] = "media/does_not_exist.png"
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(g))
    with pytest.raises(FileNotFoundError, match="does_not_exist"):
        build_site(bad, tmp_path / "site")
