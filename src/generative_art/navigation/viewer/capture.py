"""Screenshots of a built site with headless Chromium (Playwright), and a scrub recorded as numbered frames."""

from __future__ import annotations

from pathlib import Path


def _first_passage(page) -> tuple[str, str] | None:
    """A node with at least one passage under the current method, preferring a generated one."""
    return page.evaluate(
        """() => {
          const G = window.GRAPH, m = window.VIEWER.state.method;
          const ok = e => e.source === 'curator' || e.method === m;
          const es = G.edges.filter(ok);
          const gen = es.find(e => e.transition && e.transition.kind === 'generated');
          const e = es.find(e => e.transition && e.transition.kind !== 'generated') || gen;
          return e ? [e.a, e.b] : null;
        }"""
    )


def capture(site: Path, out: Path, label: str, width: int = 1440, height: int = 900, scrub_frames: int = 60) -> list[Path]:
    """Write map, selected, player_000/050/100 PNGs and scrub frames into ``out``; return the PNG paths."""
    from playwright.sync_api import sync_playwright

    site = Path(site).resolve()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    shots: list[Path] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto((site / "index.html").as_uri())
        page.wait_for_function("window.VIEWER !== undefined")
        page.wait_for_timeout(1000)

        def shot(name: str) -> None:
            path = out / f"{label}-{name}.png"
            page.screenshot(path=str(path))
            shots.append(path)

        shot("map")
        pair = _first_passage(page)
        if pair is None:
            browser.close()
            return shots
        a, b = pair
        page.click(f'.node[data-id="{a}"]')
        page.wait_for_timeout(400)
        shot("selected")
        page.click(f'#dests button[data-dest="{b}"]')
        page.wait_for_timeout(300)
        for t, name in ((0, "player_000"), (0.5, "player_050"), (1, "player_100")):
            page.evaluate(f"window.VIEWER.setT({t})")
            page.wait_for_timeout(250)
            shot(name)
        frames = out / f"{label}-scrub"
        frames.mkdir(exist_ok=True)
        page.evaluate(f"window.VIEWER.openPlayer('{a}', '{b}', window.VIEWER.state.edge)")
        for k in range(scrub_frames + 1):
            page.evaluate(f"window.VIEWER.setT({k / scrub_frames})")
            page.wait_for_timeout(30)
            page.screenshot(path=str(frames / f"{k:04d}.png"))
        gen = page.evaluate(
            """() => { const i = window.GRAPH.edges.findIndex(e => e.transition && e.transition.kind === 'generated');
                       return i < 0 ? null : [window.GRAPH.edges[i].a, window.GRAPH.edges[i].b, i]; }"""
        )
        if gen is not None:
            page.evaluate(f"window.VIEWER.select('{gen[0]}', true); window.VIEWER.openPlayer('{gen[0]}', '{gen[1]}', {gen[2]})")
            page.evaluate("window.VIEWER.setT(0.5)")
            page.wait_for_timeout(300)
            shot("player_generated_050")
        browser.close()
    return shots


def assemble_mp4(frames_dir: Path, mp4: Path, fps: int = 20) -> Path:
    import imageio.v2 as imageio

    paths = sorted(Path(frames_dir).glob("*.png"))
    if not paths:
        raise FileNotFoundError(f"no frames in {frames_dir}")
    with imageio.get_writer(str(mp4), fps=fps, codec="libx264", quality=8, macro_block_size=4) as w:
        for pth in paths:
            w.append_data(imageio.imread(pth))
    return mp4
