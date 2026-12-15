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
    assert 0 < oa < 1 and 0 < ob < 1 and abs(oa + ob - 1) < 1e-6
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
    page.evaluate(f"window.VIEWER.select({e['a']!r}, true); window.VIEWER.openPlayer({e['a']!r}, {e['b']!r}, {i})")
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
