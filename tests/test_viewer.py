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


def graph_file(tmp_path: Path, name: str) -> Path:
    """A graph written apart from the output directory (the build refuses an output inside the graph's folder)."""
    d = tmp_path / "graphs"
    d.mkdir(exist_ok=True)
    return d / name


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
    empty = graph_file(tmp_path, "empty.json")
    empty.write_text(json.dumps({"schema": 1, "methods": {}, "nodes": [], "edges": [], "media_root": str(empty.parent)}))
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
    bad = graph_file(tmp_path, "bad.json")
    bad.write_text(json.dumps(g))
    with pytest.raises(GraphError, match=message):
        build_site(bad, tmp_path / "site")
    assert not (tmp_path / "site" / "index.html").exists()
    assert main(["build", "--graph", str(bad), "--out", str(tmp_path / "site2")]) == 2
    assert "refused" in capsys.readouterr().err


def test_missing_image_is_refused_not_skipped(fixture_graph: Path, tmp_path: Path):
    g = json.loads(fixture_graph.read_text())
    g["nodes"][0]["image"] = "media/does_not_exist.png"
    bad = graph_file(tmp_path, "bad.json")
    bad.write_text(json.dumps(g))
    with pytest.raises(FileNotFoundError, match="does_not_exist"):
        build_site(bad, tmp_path / "site")


def _snapshot(root: Path) -> dict:
    return {p.relative_to(root): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


@pytest.mark.parametrize("where", ["equal", "inside", "contains"])
def test_output_overlapping_the_sources_is_refused_and_touches_nothing(fixture_graph: Path, tmp_path: Path, where, capsys):
    fx = fixture_graph.parent
    out = {"equal": fx, "inside": fx / "media", "contains": tmp_path}[where]
    before = _snapshot(fx)
    with pytest.raises(GraphError, match="overlaps the source"):
        build_site(fixture_graph, out)
    assert main(["build", "--graph", str(fixture_graph), "--out", str(out)]) == 2
    assert "overlaps the source" in capsys.readouterr().err
    assert _snapshot(fx) == before


def test_failed_rebuild_leaves_the_previous_site_intact(fixture_graph: Path, tmp_path: Path):
    site = tmp_path / "site"
    build_site(fixture_graph, site)
    before = _snapshot(site)
    g = json.loads(fixture_graph.read_text())
    g["nodes"][-1]["image"] = "media/gone.png"
    bad = graph_file(tmp_path, "bad.json")
    bad.write_text(json.dumps(g))
    with pytest.raises(FileNotFoundError, match="gone.png"):
        build_site(bad, site)
    assert _snapshot(site) == before
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(["fx", "site", "graphs"])


@pytest.mark.parametrize("case", ["empty_frames_dir", "no_asset", "missing_clip", "missing_frames_dir"])
def test_generated_transition_without_its_asset_is_refused(fixture_graph: Path, tmp_path: Path, case):
    g = json.loads(fixture_graph.read_text())
    i = next(k for k, e in enumerate(g["edges"]) if e["transition"]["kind"] == "generated")
    tr = g["edges"][i]["transition"]
    if case == "empty_frames_dir":
        (tmp_path / "fx" / "media" / "empty").mkdir()
        tr["frames_dir"] = "media/empty"
    elif case == "no_asset":
        tr.pop("frames_dir")
    elif case == "missing_clip":
        tr.pop("frames_dir")
        tr["clip"] = "media/nope.mp4"
    else:
        tr["frames_dir"] = "media/nope"
    bad = graph_file(tmp_path, "bad.json")
    bad.write_text(json.dumps(g))
    with pytest.raises(FileNotFoundError, match=rf"edge {i} \("):
        build_site(bad, tmp_path / "site")
    assert not (tmp_path / "site").exists()


def test_source_image_inside_out_is_refused_and_not_deleted(fixture_graph: Path, tmp_path: Path):
    site = tmp_path / "site"
    build_site(fixture_graph, site)
    original = site / "original.png"
    original.write_bytes((fixture_graph.parent / "media" / "synthetic_01.png").read_bytes())
    g = json.loads(fixture_graph.read_text())
    g["nodes"][0]["image"] = str(original.resolve())  # absolute, outside the declared roots
    bad = graph_file(tmp_path, "abs.json")
    bad.write_text(json.dumps(g))
    before = _snapshot(site)
    with pytest.raises(GraphError, match="lie inside it"):
        build_site(bad, site)
    assert _snapshot(site) == before and original.is_file()


def test_non_site_directory_is_not_replaced(fixture_graph: Path, tmp_path: Path, capsys):
    out = tmp_path / "someones_folder"
    out.mkdir()
    (out / "notes.txt").write_text("keep me")
    with pytest.raises(GraphError, match="not a site this viewer built"):
        build_site(fixture_graph, out)
    assert main(["build", "--graph", str(fixture_graph), "--out", str(out)]) == 2
    assert _snapshot(out) == {Path("notes.txt"): b"keep me"}
    empty = tmp_path / "empty_out"
    empty.mkdir()
    build_site(fixture_graph, empty)  # an empty directory is fine
    assert (empty / "index.html").is_file()
    build_site(fixture_graph, empty)  # and a site we built is replaced
