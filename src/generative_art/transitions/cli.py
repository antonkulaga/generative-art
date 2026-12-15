"""Command line: `uv run python -m generative_art.transitions {crossfade,sheet,compare} ...`."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from .baseline import crossfade as run_crossfade
from .frames import FrameSourceError
from .sheets import make_compare, make_sheet

app = typer.Typer(add_completion=False, no_args_is_help=True, help="Baseline transitions and contact sheets.")


def _parse_color(text: str) -> tuple[int, int, int]:
    parts = text.split(",")
    if len(parts) != 3 or not all(p.strip().isdigit() and 0 <= int(p) <= 255 for p in parts):
        raise typer.BadParameter(f"colour must be R,G,B with 0..255 each, got {text!r}")
    return tuple(int(p) for p in parts)  # type: ignore[return-value]


def _fail(exc: Exception) -> None:
    typer.echo(f"error: {type(exc).__name__}: {exc}", err=True)
    raise typer.Exit(code=2)


@app.command()
def crossfade(
    image_a: Path,
    image_b: Path,
    out_dir: Annotated[Path, typer.Option("--out-dir")],
    num_frames: Annotated[int, typer.Option("--num-frames")] = 48,
    fps: Annotated[float, typer.Option("--fps")] = 24.0,
    height: Annotated[int, typer.Option("--height")] = 512,
    width: Annotated[int, typer.Option("--width")] = 512,
    pad_color: Annotated[str, typer.Option("--pad-color", help="R,G,B")] = "255,255,255",
    overwrite: Annotated[bool, typer.Option("--overwrite", help="replace frames/clip/run.json in out-dir")] = False,
) -> None:
    """Labelled baseline crossfade A -> B: PNG frames, clip.mp4 and run.json in OUT_DIR."""
    try:
        rec = run_crossfade(image_a, image_b, out_dir, num_frames, fps, width, height, _parse_color(pad_color),
                            overwrite)
    except (FrameSourceError, ValueError, FileExistsError) as exc:
        _fail(exc)
    typer.echo(f"{rec['label']}: {rec['num_frames']} frames -> {rec['outputs']['clip']}")


@app.command()
def sheet(
    source: Path,
    out: Annotated[Path, typer.Option("--out")],
    label: Annotated[str, typer.Option("--label", help="evidence label first, e.g. 'model output: ...'")],
    count: Annotated[int, typer.Option("--count")] = 8,
    columns: Annotated[int | None, typer.Option("--columns")] = None,
    thumb_width: Annotated[int, typer.Option("--thumb-width")] = 256,
) -> None:
    """Contact sheet of a clip (MP4 or frame directory), first and last frame included."""
    try:
        meta = make_sheet(source, out, label, count, columns, thumb_width)
    except (FrameSourceError, ValueError) as exc:
        _fail(exc)
    typer.echo(f"sheet of frames {meta['indices']} of {meta['num_frames']} -> {meta['out']}")


@app.command()
def compare(
    baseline: Annotated[Path, typer.Option("--baseline")],
    generated: Annotated[Path, typer.Option("--generated")],
    out: Annotated[Path, typer.Option("--out")],
    count: Annotated[int, typer.Option("--count")] = 8,
    baseline_label: Annotated[str | None, typer.Option("--baseline-label")] = None,
    generated_label: Annotated[str | None, typer.Option("--generated-label")] = None,
    title: Annotated[str | None, typer.Option("--title")] = None,
    thumb_width: Annotated[int, typer.Option("--thumb-width")] = 256,
) -> None:
    """Baseline row above generated row at the same normalised positions; labels default to each run.json."""
    try:
        meta = make_compare(baseline, generated, out, count, baseline_label, generated_label, title, thumb_width)
    except (FrameSourceError, ValueError) as exc:
        _fail(exc)
    typer.echo(f"compare sheet -> {meta['out']}")
