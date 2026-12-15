"""The built viewer in headless Chromium: select, choose a destination, scrub, read the evidence label."""

from pathlib import Path

import pytest

from generative_art.navigation.viewer import build_site
from generative_art.navigation.viewer.fixture import make_fixture

sync_api = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # browser binary missing: skip, do not pass
            pytest.skip(f"chromium not available: {exc}")
        yield b
        b.close()


def test_scrub_shows_only_archival_at_the_ends(browser, tmp_path: Path):
    site = tmp_path / "site"
    build_site(make_fixture(tmp_path / "fx"), site)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((site / "index.html").as_uri())
    page.wait_for_function("window.VIEWER !== undefined")

    a = page.evaluate("window.GRAPH.nodes[0].id")
    page.click(f'.node[data-id="{a}"]')
    assert page.locator("#panel-body").is_visible()
    assert page.locator(".evidence").inner_text().lower() == "archival source"
    dest = page.locator("#dests button").first
    b = dest.get_attribute("data-dest")
    dest.click()
    assert page.locator("#player").is_visible()
    titles = page.evaluate(f"[window.GRAPH.nodes.find(n => n.id === '{a}').title, window.GRAPH.nodes.find(n => n.id === '{b}').title]")
    label = page.evaluate("window.GRAPH.edges[window.VIEWER.state.edge].transition.label")

    def at(t):
        page.locator("#slider").fill(str(t))
        page.locator("#slider").dispatch_event("input")
        op = lambda sel: float(page.eval_on_selector(sel, "e => getComputedStyle(e).opacity"))
        return page.locator("#caption").inner_text(), op("#layerA"), op("#layerB")

    cap, oa, ob = at(0)
    assert cap.lower().startswith("archival source") and titles[0] in cap
    assert (oa, ob) == (1.0, 0.0)
    cap, oa, ob = at(0.5)
    assert label in cap and "archival" not in cap.lower()
    assert oa == 1.0 and 0 < ob < 1
    cap, oa, ob = at(1)
    assert cap.lower().startswith("archival source") and titles[1] in cap
    assert (oa, ob) == (0.0, 1.0)
    # arriving at B selects it and extends the walked path
    assert page.evaluate("window.VIEWER.state.sel") == b
    assert page.evaluate("window.VIEWER.state.path") == [a, b]
    assert page.locator("#crumbs").inner_text().split("→")[-1].strip() == titles[1]
    assert errors == []


def test_null_metadata_renders_unknown(browser, tmp_path: Path):
    site = tmp_path / "site"
    build_site(make_fixture(tmp_path / "fx"), site)
    page = browser.new_page()
    page.goto((site / "index.html").as_uri())
    page.wait_for_function("window.VIEWER !== undefined")
    nid = page.evaluate("window.GRAPH.nodes.find(n => n.creator === null).id")
    page.click(f'.node[data-id="{nid}"]')
    cells = page.locator("#meta dd").all_inner_texts()
    labels = page.locator("#meta dt").all_inner_texts()
    assert dict(zip(labels, cells))["Creator"] == "unknown"


@pytest.mark.parametrize("viewport", [(1440, 900), (1920, 1080)])
def test_every_thumbnail_is_reachable_in_every_layout(browser, tmp_path: Path, viewport):
    """The element at each thumbnail's centre is that node, in every method's layout, on a dense clustered map."""
    site = tmp_path / "site"
    build_site(make_fixture(tmp_path / "fx", n_nodes=48, with_generated=False, clustered=True), site)
    page = browser.new_page(viewport={"width": viewport[0], "height": viewport[1]})
    page.goto((site / "index.html").as_uri())
    page.wait_for_function("window.VIEWER !== undefined")
    methods = page.evaluate("Object.keys(window.GRAPH.methods)")
    assert methods
    for m in methods:
        page.evaluate(f"window.VIEWER.setMethod({m!r})")
        page.wait_for_timeout(1000)  # the move animates for 750 ms
        hidden = page.evaluate(
            """() => [...document.querySelectorAll('.node')].filter(el => {
                 const r = el.getBoundingClientRect();
                 const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
                 return !hit || hit.closest('.node') !== el;
               }).map(el => el.dataset.id)"""
        )
        assert hidden == [], f"{m}: covered at centre: {hidden}"


def test_switching_passages_on_one_pair(browser, tmp_path: Path):
    import json

    from generative_art.navigation.graph import attach_passage

    gp = make_fixture(tmp_path / "fx")
    g = json.loads(gp.read_text())
    e = next(e for e in g["edges"] if e["source"] == "model" and e["method"] == "dinov3")
    fdir = tmp_path / "fx" / "media" / "frames_synthetic"
    (fdir / "matches.png").write_bytes((fdir / "0000.png").read_bytes())  # not a frame
    attach_passage(g, e["a"], e["b"], {"kind": "computed", "method": "warp", "frames_dir": "media/frames_synthetic",
                                       "frames_glob": "0*.png", "run_id": "t", "label": "Test warp (not generated)"})
    gp.write_text(json.dumps(g))
    site = tmp_path / "site"
    build_site(gp, site)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto((site / "index.html").as_uri())
    page.wait_for_function("window.VIEWER !== undefined")
    i = page.evaluate(f"window.GRAPH.edges.findIndex(x => x.a === {e['a']!r} && x.b === {e['b']!r} && x.method === 'dinov3')")
    page.evaluate(f"window.VIEWER.select({e['a']!r}, true); window.VIEWER.openPair({e['a']!r}, {e['b']!r})")
    assert page.locator("#passages button").all_inner_texts() == ["Crossfade", "Computed: warp"]
    assert len(page.evaluate(f"window.GRAPH.edges[{i}].transitions[1].frames")) == 24  # matches.png left out
    page.locator("#passages button").nth(1).click()
    page.evaluate("window.VIEWER.setT(0.5)")
    assert page.locator("#caption").inner_text().lower().startswith("computed passage, not generated")
    assert page.locator("#layerF").is_visible() and "not generated" in page.locator("#seam").inner_text().lower()
    page.evaluate("window.VIEWER.setT(0)")
    assert page.locator("#caption").inner_text().lower().startswith("archival source")
    assert not page.locator("#layerF").is_visible()
    page.locator("#passages button").nth(0).click()
    page.evaluate("window.VIEWER.setT(0.5)")
    assert page.locator("#caption").inner_text().lower().startswith("crossfade")
    assert not page.locator("#layerF").is_visible()


def test_balance_ends_reproduce_the_builds_single_encoder_links(browser, tmp_path: Path):
    import json

    import numpy as np

    from generative_art.embeddings.encoders import EncoderConfig
    from generative_art.navigation.build import build_graph
    from test_archive_manifest import make_images

    root = tmp_path / "root"
    recs = make_images(root, 24)
    ids = sorted(r["id"] for r in recs)
    rng = np.random.default_rng(7)
    vectors = {"dinov3": rng.normal(size=(24, 16)), "siglip2": rng.normal(size=(24, 8))}
    cfg = EncoderConfig("x", "model/x", "rev", {"kind": "t"})
    curator = [{"a": ids[0], "b": ids[5], "source": "curator", "method": None, "score": None, "note": "t",
                "transition": {"kind": "crossfade", "label": "Baseline crossfade (not generated)", "asset": None}}]
    g = build_graph(recs, vectors, ids, {"dinov3": cfg, "siglip2": cfg}, root, "M.jsonl", k=3, curator=curator)
    assert g["similarity"]["ids"] == ids and len(g["similarity"]["dinov3"]) == 24
    gp = tmp_path / "graphs" / "g.json"
    gp.parent.mkdir()
    gp.write_text(json.dumps(g))
    site = tmp_path / "site"
    build_site(gp, site)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto((site / "index.html").as_uri())
    page.wait_for_function("window.VIEWER !== undefined")
    assert page.locator("#balance").is_visible()
    for alpha, method in ((1, "dinov3"), (0, "siglip2")):
        page.evaluate(f"window.VIEWER.setAlpha({alpha})")
        got = {tuple(sorted(p)) for p in page.evaluate("window.VIEWER.links()")}
        want = {(e["a"], e["b"]) for e in g["edges"] if e["source"] == "model" and e["method"] == method}
        assert got == want, method
        assert page.locator("#edges line.curator").count() == 1  # curator links always in view
    page.evaluate("window.VIEWER.setAlpha(0.5)")
    mid = {tuple(sorted(p)) for p in page.evaluate("window.VIEWER.links()")}
    assert mid  # links exist at the middle; which ones is the z-mixture's business


def test_crossfade_midpoint_is_the_mean_of_its_ends(browser, tmp_path: Path):
    """Rendered pixels, not opacities: at t=0.5 each stage pixel is the mean of the same pixel at t=0 and t=1,
    in the images and in their letterboxes alike (a reviewer found 50/50 opacities let the dark stage through)."""
    import io

    import numpy as np
    from PIL import Image

    site = tmp_path / "site"
    build_site(make_fixture(tmp_path / "fx"), site)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto((site / "index.html").as_uri())
    page.wait_for_function("window.VIEWER !== undefined")
    page.locator(".node").first.click()
    page.locator("#dests button").first.click()
    page.wait_for_function("[...document.querySelectorAll('#stage img.layer')].slice(0,2).every(i => i.complete && i.naturalWidth > 0)")

    def shot(t):
        page.evaluate(f"window.VIEWER.setT({t})")
        return np.asarray(Image.open(io.BytesIO(page.locator("#stage").screenshot())).convert("RGB"), dtype=float)

    a, b, mid = shot(0), shot(1), shot(0.5)
    assert a.shape == b.shape == mid.shape
    assert np.abs(a - b).mean() > 5, "fixture ends must differ for the check to mean anything"
    err = np.abs(mid - (a + b) / 2)
    assert np.percentile(err, 99) <= 3, f"midpoint departs from the mean of its ends: p99 {np.percentile(err, 99):.1f}"


def test_passage_plays_from_the_work_its_frames_start_at(browser, tmp_path: Path):
    """Edges store their ends sorted; a passage made from the edge's b to its a must still start at b. A review
    found both portrait passages playing backwards because the viewer reversed by the edge's sorted order."""
    import json

    from generative_art.navigation.graph import attach_passage

    gp = make_fixture(tmp_path / "fx")
    g = json.loads(gp.read_text())
    e = next(e for e in g["edges"] if e["source"] == "model" and e["method"] == "dinov3")
    attach_passage(g, e["b"], e["a"], {"kind": "computed", "method": "warp", "frames_dir": "media/frames_synthetic",
                                       "frames_glob": "0*.png", "run_id": "rev", "label": "Test warp (not generated)"})
    gp.write_text(json.dumps(g))
    site = tmp_path / "site"
    build_site(gp, site)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto((site / "index.html").as_uri())
    page.wait_for_function("window.VIEWER !== undefined")
    i = page.evaluate(f"window.GRAPH.edges.findIndex(x => x.a === {e['a']!r} && x.b === {e['b']!r} && x.method === 'dinov3')")
    files = page.evaluate(f"window.GRAPH.edges[{i}].transitions[1].frames")
    assert page.evaluate(f"window.GRAPH.edges[{i}].transitions[1].start") == e["b"]
    for frm, to, first in ((e["b"], e["a"], files[0]), (e["a"], e["b"], files[-1])):
        page.evaluate(f"window.VIEWER.select({frm!r}, true); window.VIEWER.openPair({frm!r}, {to!r})")
        page.evaluate("window.VIEWER.setPassage(1, 0.01)")
        assert page.evaluate("window.VIEWER.state.frames[0]") == first
        assert page.locator("#layerF").get_attribute("src") == first
