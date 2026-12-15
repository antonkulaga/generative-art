"""Exhibition mode of the built viewer in headless Chromium: the quiet evidence line, the path, the (i) panel, the fonts."""

from pathlib import Path

import pytest

from generative_art.navigation.viewer import build_site
from generative_art.navigation.viewer.build import FONT_FILES, GraphError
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


def _open(browser, site: Path, query: str = "?mode=exhibition", requests: list | None = None):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    if requests is not None:
        page.on("request", lambda r: requests.append(r.url))
    page.goto((site / "index.html").as_uri() + query)
    page.wait_for_function("window.VIEWER !== undefined")
    return page, errors


def _generated_pair(page):
    """The fixture's pair with a generated passage: (a, b, its index in the player's passage list, the passage).

    The player lists the baseline crossfade first, then the pair's prepared passages in file order."""
    return page.evaluate(
        """() => { const e = window.GRAPH.edges.find(e => (e.transitions || []).some(t => t.kind === 'generated'));
                   const prepared = e.transitions.filter(t => t.kind !== 'crossfade');
                   const g = prepared.find(t => t.kind === 'generated');
                   return [e.a, e.b, 1 + prepared.indexOf(g), g]; }"""
    )


def test_quiet_line_reads_archival_passage_archival(browser, tmp_path: Path):
    site = tmp_path / "site"
    build_site(make_fixture(tmp_path / "fx"), site)
    page, errors = _open(browser, site)
    assert page.evaluate("document.body.classList.contains('exhibition')")
    a, b, k, gen = _generated_pair(page)
    page.evaluate(f"window.VIEWER.select({a!r}, true); window.VIEWER.openPair({a!r}, {b!r})")
    assert page.locator("#expath").is_visible() and not page.locator("#controls").is_visible()
    model = gen["model"]
    want_gen = "Generated interpretation: " + model.split(" ")[0].split("/")[-1]

    def quiet(t, passage):
        page.evaluate(f"window.VIEWER.setPassage({passage}, {t})")
        return page.locator("#quiet").inner_text()

    for passage, mid in ((k, want_gen), (0, "Crossfade, not generated")):
        assert quiet(0, passage) == "Archival original"
        assert not page.locator("#layerF").is_visible()  # at the ends only the untouched original
        assert quiet(0.5, passage) == mid
        assert page.locator("#quiet").is_visible()  # the evidence line is on screen, not behind (i)
        assert quiet(1, passage) == "Archival original"
        assert not page.locator("#layerF").is_visible()
    # the seam on the stage still marks a generated frame as not archival
    page.evaluate(f"window.VIEWER.setPassage({k}, 0.5)")
    assert page.locator("#layerF").is_visible() and "not an archival image" in page.locator("#seam").inner_text().lower()
    # passage choices stay available, as small text under the path
    assert page.locator("#exrow #passages button").all_inner_texts() == ["crossfade", "generated"]
    assert errors == []


def test_info_panel_holds_the_technical_label(browser, tmp_path: Path):
    site = tmp_path / "site"
    build_site(make_fixture(tmp_path / "fx"), site)
    page, _ = _open(browser, site)
    a, b, k, gen = _generated_pair(page)
    page.evaluate(f"window.VIEWER.select({a!r}, true); window.VIEWER.openPair({a!r}, {b!r}, {k})")
    page.evaluate("window.VIEWER.setT(0.5)")
    label = gen["label"]
    assert not page.locator("#infopanel").is_visible()
    assert label not in page.locator("#player").inner_text()  # moved behind (i), not on the sheet
    page.click("#info")
    assert page.locator("#infopanel").is_visible()
    text = page.locator("#infopanel").inner_text()
    assert label in text and "run" in text.lower()
    page.keyboard.press("Escape")
    assert not page.locator("#infopanel").is_visible() and page.locator("#player").is_visible()


def test_path_fill_tracks_t_by_mouse_and_keys(browser, tmp_path: Path):
    site = tmp_path / "site"
    build_site(make_fixture(tmp_path / "fx"), site)
    page, _ = _open(browser, site)
    a, b, _k, _g = _generated_pair(page)
    page.evaluate(f"window.VIEWER.select({a!r}, true); window.VIEWER.openPair({a!r}, {b!r})")

    def fill():
        return page.evaluate("""() => { const f = document.getElementById('exfill').getBoundingClientRect();
                                         const p = document.getElementById('expath').getBoundingClientRect();
                                         return f.width / p.width; }""")

    for t in (0, 0.35, 0.5, 1):
        page.evaluate(f"window.VIEWER.setT({t})")
        assert abs(fill() - t) < 0.005
    box = page.locator("#expath").bounding_box()
    page.mouse.move(box["x"] + 0.1 * box["width"], box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(box["x"] + 0.25 * box["width"], box["y"] + box["height"] / 2)
    page.mouse.up()
    t = page.evaluate("window.VIEWER.state.t")
    assert abs(t - 0.25) < 0.01 and abs(fill() - t) < 0.005
    page.locator("#expath").focus()
    page.keyboard.press("ArrowRight")
    assert abs(page.evaluate("window.VIEWER.state.t") - (t + 0.02)) < 1e-6
    page.keyboard.press("End")
    assert page.evaluate("window.VIEWER.state.t") == 1 and page.locator("#quiet").inner_text() == "Archival original"


def test_fonts_load_from_the_site_and_nothing_leaves_file(browser, tmp_path: Path):
    site = tmp_path / "site"
    build_site(make_fixture(tmp_path / "fx"), site)
    for rel in FONT_FILES:
        assert (site / rel).is_file() and (site / rel).stat().st_size < 1_000_000, rel
    requests: list[str] = []
    page, _ = _open(browser, site, requests=requests)
    a, b, _k, _g = _generated_pair(page)
    page.evaluate(f"window.VIEWER.select({a!r}, true); window.VIEWER.openPair({a!r}, {b!r})")
    page.evaluate("document.fonts.ready")
    page.wait_for_function("document.fonts.status === 'loaded'")
    loaded = page.evaluate("[...document.fonts].filter(f => f.status === 'loaded').map(f => f.family.replace(/\"/g, ''))")
    assert {"EB Garamond", "Source Sans 3"} <= set(loaded)
    title_font = page.eval_on_selector("#exA .ex-title", "e => getComputedStyle(e).fontFamily")
    assert title_font.startswith('"EB Garamond"')
    fonts = [u for u in requests if u.endswith(".ttf")]
    assert any(u.endswith("EBGaramond-VF.ttf") for u in fonts) and any(u.endswith("SourceSans3-VF.ttf") for u in fonts)
    assert [u for u in requests if not u.startswith("file://")] == []


def test_study_stays_the_default_and_the_build_flag_opens_exhibition(browser, tmp_path: Path):
    gp = make_fixture(tmp_path / "fx")
    study, ex = tmp_path / "study", tmp_path / "ex"
    build_site(gp, study)
    build_site(gp, ex, mode="exhibition")
    with pytest.raises(GraphError):
        build_site(gp, tmp_path / "bad", mode="gallery")
    page, _ = _open(browser, study, query="")
    assert not page.evaluate("document.body.classList.contains('exhibition')")
    assert page.locator("#modes button[aria-pressed=true]").inner_text() == "Study"
    page, _ = _open(browser, ex, query="")
    assert page.evaluate("document.body.classList.contains('exhibition')")
    page, _ = _open(browser, ex, query="?mode=study")  # the URL wins over the build flag
    assert not page.evaluate("document.body.classList.contains('exhibition')")
    page.click('#modes button[data-mode="exhibition"]')
    assert page.evaluate("document.body.classList.contains('exhibition')")


def test_play_runs_there_and_back(browser, tmp_path: Path):
    """Exhibition's Play runs A to B, rests on B, and returns to A. A first try stopped on B: the reverse's first
    frame stamp preceded the press, so its step was zero and t=1 read as the end already reached."""
    site = tmp_path / "site"
    build_site(make_fixture(tmp_path / "fx"), site)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    # A frame's timestamp is when the frame began, which can precede the call that asked for it; make that
    # happen on every frame, as it did on the real site, so the race is not left to the machine's timing.
    page.add_init_script("""(() => { const raf = window.requestAnimationFrame.bind(window);
        window.requestAnimationFrame = cb => raf(() => cb(performance.now() - 50)); })()""")
    page.goto((site / "index.html").as_uri() + "?mode=exhibition")
    page.wait_for_function("window.VIEWER !== undefined")
    a, b, _k, _g = _generated_pair(page)
    page.evaluate(f"window.VIEWER.select({a!r}, true); window.VIEWER.openPair({a!r}, {b!r})")
    page.click("#explay")
    page.wait_for_function("window.VIEWER.state.t === 1", timeout=9000)
    page.wait_for_function("window.VIEWER.state.t > 0 && window.VIEWER.state.t < 0.9", timeout=5000)
    page.wait_for_function("window.VIEWER.state.t === 0 && window.VIEWER.state.playing === null", timeout=9000)
    assert page.locator("#quiet").inner_text() == "Archival original" and errors == []
