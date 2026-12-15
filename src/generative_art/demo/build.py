"""Build the demo page: copy each idea's pieces and write one offline, gallery-like index.html."""

from __future__ import annotations

import html
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from generative_art.demo.config import ConfigError, load, validate

MARKER = ".demo-build"
DISCLAIMER = ("Model similarity is not evidence of historical influence; generated and computed passages are "
              "interpretations, not archival images.")


def _overlaps(a: Path, b: Path) -> bool:
    """True when a equals b, contains it, or lies inside it."""
    a, b = a.resolve(), b.resolve()
    return a == b or a in b.parents or b in a.parents


def _git_commit() -> str:
    """The commit of the code that builds the page, with '+dirty' for uncommitted changes; 'unknown' if git fails."""
    here = Path(__file__).resolve().parent
    try:
        rev = subprocess.run(["git", "-C", str(here), "rev-parse", "--short=12", "HEAD"], capture_output=True,
                             text=True, timeout=10, check=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(here), "status", "--porcelain", "--", "."], capture_output=True,
                               text=True, timeout=10, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return rev + ("+dirty" if dirty else "") if rev else "unknown"


def _poster(video: Path, poster: Path) -> bool:
    """A still at about one second, so the page shows a frame even where the browser cannot play the codec."""
    try:
        import imageio_ffmpeg

        ff = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run([ff, "-loglevel", "error", "-y", "-ss", "1", "-i", str(video), "-frames:v", "1",
                        "-vf", "scale='min(1280,iw)':-2", str(poster)], check=True, timeout=60)
    except Exception:  # noqa: BLE001 - a missing poster is reported by the caller, never fatal
        return False
    return poster.exists()


def _e(s: object) -> str:
    return html.escape(str(s), quote=True)


def _paragraphs(text: str) -> str:
    return "".join(f"<p>{_e(p.strip())}</p>" for p in text.strip().split("\n\n") if p.strip())


CSS = """
:root { color-scheme: dark; --bg:#111110; --panel:#1a1a19; --ink:#e8e4da; --dim:#9a958a; --line:#2c2b29;
  --ev-archival:#c9b98f; --ev-prototype:#8fb4c9; --ev-model:#d79a6a; --ev-concept:#a99ad7; }
* { box-sizing: border-box; }
html, body { margin:0; background:var(--bg); color:var(--ink); }
body { font: 16px/1.55 system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; }
header.top { padding: 72px 6vw 40px; border-bottom:1px solid var(--line); }
header.top h1 { font: 400 40px/1.15 Georgia, "Times New Roman", serif; margin:0 0 12px; letter-spacing:.01em; }
header.top p { color:var(--dim); max-width: 60em; margin: 0; }
nav.toc { padding: 16px 6vw; border-bottom:1px solid var(--line); display:flex; gap:28px; flex-wrap:wrap;
  position: sticky; top:0; background:rgba(17,17,16,.94); z-index:2; }
nav.toc a { color:var(--dim); text-decoration:none; font-size:14px; letter-spacing:.04em; }
nav.toc a:hover { color:var(--ink); }
section.idea { padding: 64px 6vw 56px; border-bottom:1px solid var(--line); }
section.idea h2 { font: 400 32px/1.2 Georgia, "Times New Roman", serif; margin:0 0 6px; }
section.idea .num { color:var(--dim); font-size:13px; letter-spacing:.12em; text-transform:uppercase; }
.lede { max-width: 46em; color:#d8d3c8; }
.status { display:grid; grid-template-columns: repeat(auto-fit, minmax(min(280px, 100%), 1fr)); gap: 16px 40px;
  max-width: 70em; margin: 20px 0 36px; }
.status div { border-left: 2px solid var(--line); padding: 2px 0 2px 16px; }
.status h3 { font-size:12px; letter-spacing:.14em; text-transform:uppercase; color:var(--dim); margin:0 0 4px;
  font-weight:500; }
.status p { margin:0; font-size:15px; }
.pieces { display:grid; grid-template-columns: repeat(auto-fill, minmax(min(520px, 100%), 1fr)); gap: 36px 32px; }
figure.piece { margin:0; background:var(--panel); border:1px solid var(--line); border-radius:3px; overflow:hidden; }
figure.piece.wide { grid-column: 1 / -1; }
.frame { position:relative; background:#0b0b0a; display:flex; align-items:center; justify-content:center; }
.frame img, .frame video { display:block; width:100%; height:auto; max-height: 78vh; object-fit: contain; }
.frame a.siteframe { display:flex; align-items:center; justify-content:center; width:100%; min-height: 220px;
  color:var(--ink); text-decoration:none; font: 400 24px Georgia, serif; border: 0; }
.frame a.siteframe:hover { background:#161615; }
.badge { display:inline-block; margin: 0 0 8px; font-size:11px; letter-spacing:.14em; text-transform:uppercase;
  padding: 3px 9px; border-radius: 2px; border:1px solid currentColor; }
figcaption .text { display:block; }
.badge[data-evidence="archival source"] { color:var(--ev-archival); }
.badge[data-evidence="prototype capture"] { color:var(--ev-prototype); }
.badge[data-evidence="model output"] { color:var(--ev-model); }
.badge[data-evidence="concept visualization"] { color:var(--ev-concept); }
figcaption { padding: 14px 18px 16px; font-size:14.5px; color:#d6d1c6; }
figcaption .meta { display:block; margin-top:8px; color:var(--dim); font-size:12.5px; }
figcaption .meta code { font-family: ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace; font-size:12px; }
footer { padding: 40px 6vw 64px; color:var(--dim); font-size:13.5px; }
footer p { margin: 4px 0; max-width: 70em; }
footer .disclaimer { color:var(--ink); margin-bottom: 14px; }
figcaption, footer { overflow-wrap: anywhere; }
@media (max-width: 1100px) {
  nav.toc { position: static; gap: 10px 20px; }
  header.top, section.idea { padding-block: 28px; }
  header.top h1 { font-size: 32px; }
  .frame a.siteframe { min-height: 100px; font-size: 20px; }
}
"""


def _piece_html(idea_slug: str, n: int, piece: dict, href: str, poster: str | None) -> str:
    ev = piece["evidence"]
    kind = piece["kind"]
    badge = f'<span class="badge" data-evidence="{_e(ev)}">{_e(ev)}</span>'
    if kind == "image":
        media = (f'<a href="{_e(href)}" target="_blank" rel="noopener"><img src="{_e(href)}" loading="lazy" '
                 f'alt="{_e(piece["caption"])}"></a>')
    elif kind == "video":
        p = f' poster="{_e(poster)}"' if poster else ""
        media = f'<video controls preload="metadata"{p} src="{_e(href)}"></video>'
    else:
        label = piece.get("link_text", "open the interactive map")
        media = f'<a class="siteframe" href="{_e(href)}" target="_blank" rel="noopener">{_e(label)}</a>'
    meta = []
    if piece.get("run_id"):
        meta.append(f'run <code>{_e(piece["run_id"])}</code>')
    if piece.get("source_ids"):
        meta.append("sources " + ", ".join(f"<code>{_e(s)}</code>" for s in piece["source_ids"]))
    meta_html = f'<span class="meta">{" · ".join(meta)}</span>' if meta else ""
    wide = " wide" if piece.get("wide") else ""
    return (f'<figure class="piece{wide}" data-piece="{_e(idea_slug)}/{n}" data-kind="{_e(kind)}">'
            f'<div class="frame">{media}</div>'
            f'<figcaption>{badge}<span class="text">{_e(piece["caption"])}</span>{meta_html}</figcaption></figure>')


def render(cfg: dict, hrefs: dict[tuple[str, int], tuple[str, str | None]], generated_utc: str, commit: str) -> str:
    """The page as one HTML string. ``hrefs`` maps (idea slug, piece number) to (href, poster href or None)."""
    title = cfg.get("title", "Between the Works: the sprint's ideas")
    intro = cfg.get("intro", "")
    toc = "".join(f'<a href="#{_e(i["slug"])}">{_e(i["title"])}</a>' for i in cfg["ideas"])
    sections = []
    for k, idea in enumerate(cfg["ideas"], start=1):
        pieces = "".join(_piece_html(idea["slug"], n, p, *hrefs[(idea["slug"], n)])
                         for n, p in enumerate(idea["pieces"], start=1))
        sections.append(
            f'<section class="idea" id="{_e(idea["slug"])}">'
            f'<div class="num">Idea {k} of {len(cfg["ideas"])}</div><h2>{_e(idea["title"])}</h2>'
            f'<div class="lede">{_paragraphs(idea["description"])}</div>'
            f'<div class="status"><div><h3>Works today</h3><p>{_e(idea["works_today"])}</p></div>'
            f'<div><h3>Missing</h3><p>{_e(idea["missing"])}</p></div></div>'
            f'<div class="pieces">{pieces}</div></section>')
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(title)}</title><style>{CSS}</style></head>
<body>
<header class="top"><h1>{_e(title)}</h1>{_paragraphs(intro) if intro else ""}</header>
<nav class="toc">{toc}</nav>
{"".join(sections)}
<footer>
<p class="disclaimer">{_e(DISCLAIMER)}</p>
<p>Every piece carries one of four labels: archival source, prototype capture, model output, concept visualization.
Readings in the captions are the agents', provisional.</p>
<p>Generated <time id="gen" datetime="{_e(generated_utc)}">{_e(generated_utc)}</time> from commit
<code>{_e(commit)}</code>.</p>
</footer>
<script>
(function(){{var t=document.getElementById('gen');var d=new Date(t.getAttribute('datetime'));
if(!isNaN(d)){{t.textContent=d.toLocaleString()+' local ('+t.getAttribute('datetime')+')';}}}})();
</script>
</body></html>
"""


README = """Demo and review pack, built by generative_art.demo from {config}.

Open the page:
  open index.html in a browser (file://{out}/index.html), or serve the folder:
  uv run python -m generative_art.navigation.viewer serve --dir {out} --port 8766
  then visit http://127.0.0.1:8766/

The first interactive site (subsequent sites use site-2, site-3 and so on):
  uv run python -m generative_art.navigation.viewer serve --dir {out}/site --port 8765
  then visit http://127.0.0.1:8765/

Rebuild after editing the configuration:
  uv run python -m generative_art.demo build --config {config} --out {out}

Generated {generated} from commit {commit}.
{disclaimer}
"""


def build(config_path: Path, out: Path, root: Path) -> dict:
    """Validate, then copy every piece and write index.html and README.txt into ``out``.

    Refuses (ConfigError, listing every problem, nothing written) when the configuration is invalid, when ``out``
    overlaps a piece's source or the root itself, or when ``out`` exists, is not empty and is not an earlier demo
    build. Never deletes a source.
    """
    config_path, out, root = Path(config_path), Path(out), Path(root)
    cfg = load(config_path)
    problems = validate(cfg, root)
    if not problems:
        if out.resolve() == root.resolve() or out.resolve() in root.resolve().parents:
            problems.append(f"output {out} is the root {root} or contains it")
        for idea in cfg["ideas"]:
            for n, piece in enumerate(idea["pieces"], start=1):
                src = root / piece["path"]
                if _overlaps(out, src):
                    problems.append(f"output {out} overlaps the source of {idea['slug']} piece {n}: {piece['path']}")
        if out.exists() and (not out.is_dir() or (any(out.iterdir()) and not (out / MARKER).exists())):
            problems.append(f"output {out} exists and is not an earlier demo build (no {MARKER}); refusing to "
                            "overwrite it")
    if problems:
        raise ConfigError(problems)

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / MARKER).write_text("written by generative_art.demo build; the whole folder is replaced on rebuild\n")
    hrefs: dict[tuple[str, int], tuple[str, str | None]] = {}
    notes: list[str] = []
    copied = 0
    sites = 0
    for idea in cfg["ideas"]:
        slug = idea["slug"]
        for n, piece in enumerate(idea["pieces"], start=1):
            src = root / piece["path"]
            if piece["kind"] == "site":
                sites += 1
                directory = "site" if sites == 1 else f"site-{sites}"
                shutil.copytree(src, out / directory, symlinks=False)
                hrefs[(slug, n)] = (f"{directory}/index.html", None)
            else:
                dest = out / "media" / slug / f"{n:02d}-{src.name}"
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)
                poster_href = None
                if piece["kind"] == "video":
                    poster = dest.with_suffix(".poster.jpg")
                    if _poster(src, poster):
                        poster_href = poster.relative_to(out).as_posix()
                    else:
                        notes.append(f"no poster frame for {piece['path']} (the video still plays where supported)")
                hrefs[(slug, n)] = (dest.relative_to(out).as_posix(), poster_href)
            copied += 1
    generated = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    commit = _git_commit()
    (out / "index.html").write_text(render(cfg, hrefs, generated, commit), encoding="utf-8")
    (out / "README.txt").write_text(README.format(config=config_path, out=out.resolve(), generated=generated,
                                                  commit=commit, disclaimer=DISCLAIMER), encoding="utf-8")
    return {"out": out, "ideas": len(cfg["ideas"]), "pieces": copied, "commit": commit, "notes": notes}
