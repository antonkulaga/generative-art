"""The demo builder on configurations and pieces made at run time: what is built, and what is refused."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from PIL import Image

from generative_art.demo.build import DISCLAIMER, build
from generative_art.demo.config import EVIDENCE, ConfigError


def _img(path: Path, colour: tuple[int, int, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (32, 24), colour).save(path)


def _toml_piece(p: dict) -> str:
    lines = ["  [[ideas.pieces]]"]
    for k, v in p.items():
        if isinstance(v, list):
            lines.append(f"  {k} = [" + ", ".join(f'"{x}"' for x in v) + "]")
        else:
            lines.append(f'  {k} = "{v}"')
    return "\n".join(lines)


def _toml(ideas: list[dict]) -> str:
    out = ['title = "fixture demo"']
    for idea in ideas:
        out.append("[[ideas]]")
        for k in ("slug", "title", "description", "works_today", "missing"):
            if k in idea:
                out.append(f'{k} = "{idea[k]}"')
        out.extend(_toml_piece(p) for p in idea.get("pieces", []))
    return "\n".join(out) + "\n"


@pytest.fixture
def repo(tmp_path: Path) -> dict:
    """A root with outputs/ holding three images and a site; two ideas using every evidence label."""
    root = tmp_path / "root"
    _img(root / "outputs/a/one.png", (200, 10, 10))
    _img(root / "outputs/a/two.jpg", (10, 200, 10))
    _img(root / "cache/b/three.png", (10, 10, 200))
    (root / "outputs/site").mkdir(parents=True)
    (root / "outputs/site/index.html").write_text("<!DOCTYPE html><title>site</title>")
    (root / "outputs/site/data.js").write_text("var X = 1;")
    ideas = [
        {"slug": "first", "title": "First idea", "description": "One & two <things>.", "works_today": "w1",
         "missing": "m1", "pieces": [
             {"path": "outputs/a/one.png", "kind": "image", "evidence": EVIDENCE[0], "caption": "cap one"},
             {"path": "outputs/a/two.jpg", "kind": "image", "evidence": EVIDENCE[1], "caption": "cap two",
              "run_id": "run-7", "source_ids": ["id-a", "id-b"]},
             {"path": "outputs/site", "kind": "site", "evidence": EVIDENCE[1], "caption": "the map"}]},
        {"slug": "second", "title": "Second idea", "description": "d2", "works_today": "w2", "missing": "m2",
         "pieces": [
             {"path": "cache/b/three.png", "kind": "image", "evidence": EVIDENCE[2], "caption": "cap three"},
             {"path": "outputs/a/one.png", "kind": "image", "evidence": EVIDENCE[3], "caption": "cap one again"}]},
    ]
    return {"root": root, "ideas": ideas, "tmp": tmp_path}


def _write(repo: dict, ideas: list[dict]) -> Path:
    cfg = repo["tmp"] / "demo.toml"
    cfg.write_text(_toml(ideas))
    return cfg


class _Figures(HTMLParser):
    """Collect each figure's data-piece, its badge text and the media it points at."""

    def __init__(self) -> None:
        super().__init__()
        self.figs: list[dict] = []
        self._in_badge = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "figure":
            self.figs.append({"piece": a.get("data-piece"), "badge": "", "badge_attr": None, "src": []})
        elif self.figs and tag == "span" and a.get("class") == "badge":
            self.figs[-1]["badge_attr"] = a.get("data-evidence")
            self._in_badge = True
        elif self.figs and tag in ("img", "video") and a.get("src"):
            self.figs[-1]["src"].append(a["src"])
        elif self.figs and tag == "a" and a.get("class") == "siteframe":
            self.figs[-1]["src"].append(a["href"])

    def handle_data(self, data):
        if self._in_badge:
            self.figs[-1]["badge"] += data

    def handle_endtag(self, tag):
        if tag == "span":
            self._in_badge = False


def test_valid_config_builds_every_piece_once_with_its_badge(repo):
    cfg = _write(repo, repo["ideas"])
    out = repo["root"] / "outputs/demo"
    info = build(cfg, out, repo["root"])
    page = (out / "index.html").read_text()
    parser = _Figures()
    parser.feed(page)
    expected = {(f"{i['slug']}/{n}", p["evidence"]) for i in repo["ideas"] for n, p in enumerate(i["pieces"], 1)}
    got = [(f["piece"], f["badge"].strip()) for f in parser.figs]
    assert len(got) == len(set(got))  # each piece exactly once
    assert set(got) == expected
    assert all(f["badge_attr"] == f["badge"].strip() for f in parser.figs)
    assert info["pieces"] == len(expected)
    # every page reference resolves to a copied file, and each copy equals its source byte for byte
    by_piece = {f["piece"]: f["src"] for f in parser.figs}
    for idea in repo["ideas"]:
        for n, p in enumerate(idea["pieces"], 1):
            (href,) = by_piece[f"{idea['slug']}/{n}"]
            target = out / href
            assert target.is_file()
            if p["kind"] == "site":
                assert href == "site/index.html"
                assert (out / "site/data.js").read_bytes() == (repo["root"] / p["path"] / "data.js").read_bytes()
            else:
                assert target.read_bytes() == (repo["root"] / p["path"]).read_bytes()
    assert DISCLAIMER in page
    assert "One &amp; two &lt;things&gt;." in page  # text is escaped, never raw HTML
    assert re.search(r'datetime="\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00"', page)
    assert "navigation.viewer serve --dir" in (out / "README.txt").read_text()
    # a rebuild replaces its own earlier output
    build(cfg, out, repo["root"])
    assert (out / "index.html").is_file()


def test_all_problems_are_listed_together_and_nothing_is_written(repo):
    ideas = repo["ideas"]
    ideas[0]["pieces"][0]["path"] = "outputs/a/missing.png"
    ideas[1]["pieces"][0]["evidence"] = "artist's choice"
    ideas.append({"slug": "empty", "title": "Empty", "description": "d", "works_today": "w", "missing": "m",
                  "pieces": []})
    cfg = _write(repo, ideas)
    out = repo["root"] / "outputs/demo"
    with pytest.raises(ConfigError) as exc:
        build(cfg, out, repo["root"])
    problems = exc.value.problems
    assert any("missing.png" in p and "does not exist" in p for p in problems)
    assert any("artist's choice" in p and "evidence" in p for p in problems)
    assert any("(empty)" in p and "no pieces" in p for p in problems)
    assert len(problems) == 3
    assert not out.exists()


@pytest.mark.parametrize("field,value,needle", [
    ("kind", "audio", "kind 'audio'"),
    ("path", "/etc/hosts", "repository-relative"),
    ("path", "outputs/../outside.png", "repository-relative"),
    ("caption", "", "'caption'"),
])
def test_each_malformed_piece_field_is_refused(repo, field, value, needle):
    repo["ideas"][1]["pieces"][0][field] = value
    cfg = _write(repo, repo["ideas"])
    with pytest.raises(ConfigError) as exc:
        build(cfg, repo["root"] / "outputs/demo", repo["root"])
    assert any(needle in p for p in exc.value.problems), exc.value.problems


def test_no_ideas_and_missing_idea_text_are_refused(repo):
    cfg = repo["tmp"] / "demo.toml"
    cfg.write_text('title = "x"\n')
    with pytest.raises(ConfigError) as exc:
        build(cfg, repo["root"] / "outputs/demo", repo["root"])
    assert exc.value.problems == ["the configuration has no [[ideas]]"]
    del repo["ideas"][0]["missing"]
    cfg = _write(repo, repo["ideas"])
    with pytest.raises(ConfigError) as exc:
        build(cfg, repo["root"] / "outputs/demo", repo["root"])
    assert any("'missing' is missing" in p for p in exc.value.problems)


@pytest.mark.parametrize("out_rel", ["outputs/a", "outputs/a/one.png/x", "outputs", "outputs/site/demo"])
def test_output_overlapping_a_source_is_refused_and_sources_survive(repo, out_rel):
    cfg = _write(repo, repo["ideas"])
    before = {p: p.read_bytes() for p in repo["root"].rglob("*") if p.is_file()}
    with pytest.raises(ConfigError) as exc:
        build(cfg, repo["root"] / out_rel, repo["root"])
    assert any("overlaps the source" in p for p in exc.value.problems)
    after = {p: p.read_bytes() for p in repo["root"].rglob("*") if p.is_file()}
    assert after == before


def test_a_foreign_nonempty_output_is_not_overwritten(repo):
    cfg = _write(repo, repo["ideas"])
    out = repo["tmp"] / "elsewhere"
    out.mkdir()
    (out / "keep.txt").write_text("someone's work")
    with pytest.raises(ConfigError) as exc:
        build(cfg, out, repo["root"])
    assert any("not an earlier demo build" in p for p in exc.value.problems)
    assert (out / "keep.txt").read_text() == "someone's work"


def test_small_screen_keeps_media_and_linked_headings_in_view(repo: dict) -> None:
    sync_api = pytest.importorskip("playwright.sync_api")
    ideas = repo["ideas"]
    ideas[0]["title"] = "Between the Works"
    ideas[1]["title"] = "What the Model Forgets"
    out = repo["root"] / "outputs/demo"
    build(_write(repo, ideas), out, repo["root"])
    with sync_api.sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except sync_api.Error as exc:
            pytest.skip(f"chromium not available: {exc}")
        page = browser.new_page(viewport={"width": 320, "height": 640})
        page.goto((out / "index.html").as_uri())
        page.locator("nav a").first.click()
        heading = page.locator("h2").first.bounding_box()
        nav = page.locator("nav").bounding_box()
        assert heading["y"] >= nav["y"] + nav["height"] - 1
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        browser.close()


def test_two_sites_are_independent_and_require_version_two(repo: dict) -> None:
    root = repo["root"]
    (root / "outputs/second").mkdir()
    (root / "outputs/second/index.html").write_text("<title>Second</title>")
    ideas = repo["ideas"]
    first = ideas[0]["pieces"][-1]
    first["link_text"] = "Open the map"
    second = {**first, "path": "outputs/second", "link_text": "Compare <copies>"}
    ideas[1]["pieces"].append(second)
    cfg = _write(repo, ideas)
    out = root / "outputs/demo"
    with pytest.raises(ConfigError, match="at most one site"):
        build(cfg, out, root)
    cfg.write_text("version = 2\n" + cfg.read_text())
    build(cfg, out, root)
    page = (out / "index.html").read_text()
    parser = _Figures()
    parser.feed(page)
    sites = [f["src"][0] for f in parser.figs if f["src"][0].endswith("index.html")]
    assert "Open the map" in page and "Compare &lt;copies&gt;" in page
    assert len(set(sites)) == 2
    for target, piece in zip(sites, [first, second], strict=True):
        assert (out / target).read_bytes() == (root / piece["path"] / "index.html").read_bytes()


@pytest.mark.parametrize("version,problem", [("2", "link_text"), ("3", "version"), ("true", "version")])
def test_bad_site_config_is_refused_before_rebuild(repo: dict, version, problem) -> None:
    cfg = _write(repo, repo["ideas"])
    out = repo["root"] / "outputs/demo"
    build(cfg, out, repo["root"])
    previous = (out / "index.html").read_bytes()
    cfg.write_text(f"version = {version}\n" + cfg.read_text())
    with pytest.raises(ConfigError, match=problem):
        build(cfg, out, repo["root"])
    assert (out / "index.html").read_bytes() == previous
