"""The demo configuration: an ordered list of ideas, each with its pieces, validated before anything is written."""

from __future__ import annotations

import tomllib
from pathlib import Path

EVIDENCE = ("archival source", "prototype capture", "model output", "concept visualization")
KINDS = ("image", "video", "site")
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
VIDEO_EXT = {".mp4", ".webm"}
IDEA_TEXT = ("slug", "title", "description", "works_today", "missing")


class ConfigError(Exception):
    """The configuration was refused; ``problems`` lists every reason, not only the first."""

    def __init__(self, problems: list[str]):
        self.problems = list(problems)
        super().__init__(f"{len(problems)} problem(s):\n" + "\n".join(f"  - {p}" for p in problems))


def load(path: Path) -> dict:
    """Parse the TOML file; a syntax error is refused as one problem."""
    try:
        with open(path, "rb") as fh:
            return tomllib.load(fh)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError([f"{path}: not valid TOML: {exc}"]) from exc
    except FileNotFoundError as exc:
        raise ConfigError([f"{path}: no such configuration file"]) from exc


def _nonempty_str(v: object) -> bool:
    return isinstance(v, str) and v.strip() != ""


def validate(cfg: dict, root: Path) -> list[str]:
    """Return every problem with the configuration; an empty list means it may be built.

    Paths are repository-relative and resolved against ``root`` (the checkout whose ``outputs/`` and ``cache/``
    hold the pieces). Nothing is skipped: a piece that cannot be shown is a problem, never a silent omission.
    """
    problems: list[str] = []
    root = Path(root)
    ideas = cfg.get("ideas")
    if not isinstance(ideas, list) or not ideas:
        return ["the configuration has no [[ideas]]"]
    version = cfg.get("version", 1)
    if type(version) is not int or version not in (1, 2):
        problems.append("demo version must be 1 or 2")
    slugs: set[str] = set()
    sites = 0
    for i, idea in enumerate(ideas):
        where = f"idea {i + 1}"
        if not isinstance(idea, dict):
            problems.append(f"{where}: not a table")
            continue
        if _nonempty_str(idea.get("slug")):
            where = f"idea {i + 1} ({idea['slug']})"
            if idea["slug"] in slugs:
                problems.append(f"{where}: slug used twice")
            slugs.add(idea["slug"])
            if not all(c.isalnum() or c in "-_" for c in idea["slug"]):
                problems.append(f"{where}: slug may hold only letters, digits, '-' and '_'")
        for key in IDEA_TEXT:
            if not _nonempty_str(idea.get(key)):
                problems.append(f"{where}: '{key}' is missing or empty")
        pieces = idea.get("pieces")
        if not isinstance(pieces, list) or not pieces:
            problems.append(f"{where}: has no pieces (an idea with nothing to show is refused, not hidden)")
            continue
        for j, piece in enumerate(pieces):
            pw = f"{where}, piece {j + 1}"
            if not isinstance(piece, dict):
                problems.append(f"{pw}: not a table")
                continue
            kind = piece.get("kind")
            if kind not in KINDS:
                problems.append(f"{pw}: kind {kind!r} is not one of {', '.join(KINDS)}")
            ev = piece.get("evidence")
            if ev not in EVIDENCE:
                problems.append(f"{pw}: evidence {ev!r} is not one of the four labels: {', '.join(EVIDENCE)}")
            if not _nonempty_str(piece.get("caption")):
                problems.append(f"{pw}: 'caption' is missing or empty")
            if "run_id" in piece and not _nonempty_str(piece["run_id"]):
                problems.append(f"{pw}: 'run_id' is given but empty")
            if "source_ids" in piece:
                ids = piece["source_ids"]
                if not isinstance(ids, list) or not all(_nonempty_str(x) for x in ids):
                    problems.append(f"{pw}: 'source_ids' must be a list of manifest ids")
            rel = piece.get("path")
            if not _nonempty_str(rel):
                problems.append(f"{pw}: 'path' is missing or empty")
                continue
            p = Path(rel)
            if p.is_absolute() or ".." in p.parts:
                problems.append(f"{pw}: path {rel!r} must be repository-relative, without '..'")
                continue
            if p.parts[0] not in ("outputs", "cache"):
                problems.append(f"{pw}: path {rel!r} must lie under outputs/ or cache/")
            full = root / p
            if not full.exists():
                problems.append(f"{pw}: path {rel!r} does not exist under {root}")
                continue
            if kind == "site":
                sites += 1
                if version == 2 and not _nonempty_str(piece.get("link_text")):
                    problems.append(f"{pw}: a version 2 site needs 'link_text'")
                if not full.is_dir() or not (full / "index.html").is_file():
                    problems.append(f"{pw}: a site piece must be a directory holding index.html: {rel!r}")
            elif kind == "image":
                if not full.is_file() or full.suffix.lower() not in IMAGE_EXT:
                    problems.append(f"{pw}: an image piece must be a file ending in {sorted(IMAGE_EXT)}: {rel!r}")
            elif kind == "video":
                if not full.is_file() or full.suffix.lower() not in VIDEO_EXT:
                    problems.append(f"{pw}: a video piece must be a file ending in {sorted(VIDEO_EXT)}: {rel!r}")
    if version == 1 and sites > 1:
        problems.append(f"{sites} site pieces: the page has one site/ folder, so at most one site piece")
    return problems
