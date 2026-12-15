"""Screenshots of a built demo page with headless Chromium (Playwright): the whole page and each idea's section."""

from __future__ import annotations

from pathlib import Path


def capture(demo: Path, out: Path, width: int = 1440, height: int = 900) -> list[Path]:
    """Write ``page.png`` (full page) and ``section-NN-<slug>.png`` per idea into ``out``; return the paths."""
    from playwright.sync_api import sync_playwright

    demo = Path(demo).resolve()
    index = demo / "index.html"
    if not index.is_file():
        raise FileNotFoundError(f"{index} does not exist; run build first")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    shots: list[Path] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto(index.as_uri())
        page.wait_for_load_state("load")
        # lazy images load only near the viewport: scroll through once so the full-page shot has them all
        page.evaluate("""async () => { for (let y = 0; y < document.body.scrollHeight; y += 600) {
            window.scrollTo(0, y); await new Promise(r => setTimeout(r, 60)); } window.scrollTo(0, 0); }""")
        page.wait_for_function("Array.from(document.images).every(i => i.complete)", timeout=30000)
        page.wait_for_timeout(500)
        path = out / "page.png"
        page.screenshot(path=str(path), full_page=True)
        shots.append(path)
        page.add_style_tag(content="nav.toc { position: static !important; }")  # a sticky bar would cover each section shot
        sections = page.query_selector_all("section.idea")
        for k, sec in enumerate(sections, start=1):
            slug = sec.get_attribute("id")
            path = out / f"section-{k:02d}-{slug}.png"
            sec.screenshot(path=str(path))
            shots.append(path)
        browser.close()
    return shots
