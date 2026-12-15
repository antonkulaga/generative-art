"""Contact sheets for inspecting clips: a single clip, or a baseline row above a generated row.

Each sheet carries a title naming its evidence label (one of EVIDENCE_LABELS, then free text), and each frame its
index, its normalised position u in [0, 1] and its timestamp (or "t=?" when the source states no fps).
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .frames import FrameSequence, FrameSourceError, fit_image, load_frames, video_frame_count

EVIDENCE_LABELS = ("archival source", "prototype capture", "model output", "concept visualization")

BACKGROUND = (255, 255, 255)
CELL_PAD = (236, 236, 236)
INK = (20, 20, 20)
MUTED = (90, 90, 90)


def check_evidence_label(label: str) -> str:
    """Return the evidence label `label` starts with, or raise ValueError naming the allowed ones."""
    for ev in EVIDENCE_LABELS:
        if label == ev or label.startswith(ev + ":") or label.startswith(ev + " "):
            return ev
    raise ValueError(f"label must start with one of {list(EVIDENCE_LABELS)}, got {label!r}")


def sample_indices(n: int, count: int) -> list[int]:
    """`count` evenly spaced indices into n frames, always including 0 and n-1, sorted, without repeats."""
    if n < 1:
        raise ValueError("no frames to sample")
    if count < 1:
        raise ValueError(f"count must be at least 1, got {count}")
    if n == 1 or count == 1:
        return [0]
    count = min(count, n)
    return sorted({round(k * (n - 1) / (count - 1)) for k in range(count)})


def indices_at(n: int, positions: list[float]) -> list[int]:
    """The frame index nearest each normalised position u in [0, 1] of an n-frame sequence."""
    return [round(u * (n - 1)) for u in positions]


def _font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    return ImageFont.load_default(size=size)


def _open(source: Path, wanted: list[int] | None = None) -> FrameSequence:
    source = Path(source)
    if source.is_file() and wanted is not None:
        return load_frames(source, keep=set(wanted))
    return load_frames(source)


def _count(source: Path) -> int:
    source = Path(source)
    if source.is_file():
        return video_frame_count(source)
    return load_frames(source).count


def _caption(seq: FrameSequence, idx: int) -> str:
    u = idx / (seq.count - 1) if seq.count > 1 else 0.0
    t = seq.timestamp(idx)
    ts = "t=?" if t is None else f"t={t:.2f}s"
    return f"#{idx}/{seq.count - 1}  {ts}  u={u:.2f}"


def _row_image(
    seq: FrameSequence, indices: list[int], cell_w: int, cell_h: int, columns: int, font, gap: int
) -> Image.Image:
    cap_h = font.size + 8
    rows = (len(indices) + columns - 1) // columns
    w = columns * cell_w + (columns + 1) * gap
    h = rows * (cell_h + cap_h) + (rows + 1) * gap
    img = Image.new("RGB", (w, h), BACKGROUND)
    draw = ImageDraw.Draw(img)
    for k, idx in enumerate(indices):
        r, c = divmod(k, columns)
        x = gap + c * (cell_w + gap)
        y = gap + r * (cell_h + cap_h + gap)
        thumb, _ = fit_image(Image.fromarray(seq.get(idx)), cell_w, cell_h, CELL_PAD)
        img.paste(thumb, (x, y))
        draw.rectangle((x - 1, y - 1, x + cell_w, y + cell_h), outline=(160, 160, 160))
        draw.text((x + 2, y + cell_h + 3), _caption(seq, idx), fill=INK, font=font)
    return img


def _cell_size(seq: FrameSequence, idx: int, thumb_width: int) -> tuple[int, int]:
    h, w = seq.get(idx).shape[:2]
    return thumb_width, max(1, round(thumb_width * h / w))


def _stack(parts: list[Image.Image]) -> Image.Image:
    w = max(p.width for p in parts)
    h = sum(p.height for p in parts)
    out = Image.new("RGB", (w, h), BACKGROUND)
    y = 0
    for p in parts:
        out.paste(p, (0, y))
        y += p.height
    return out


def _text_band(text: str, width: int, font, color=INK) -> Image.Image:
    band = Image.new("RGB", (width, font.size + 14), BACKGROUND)
    ImageDraw.Draw(band).text((10, 7), text, fill=color, font=font)
    return band


def make_sheet(
    source: Path, out: Path, label: str, count: int = 8, columns: int | None = None, thumb_width: int = 256
) -> dict:
    """One clip (MP4 or frame directory) as a contact sheet. `label` must start with an evidence label."""
    check_evidence_label(label)
    n = _count(source)
    indices = sample_indices(n, count)
    seq = _open(source, indices)
    columns = columns or min(len(indices), 8)
    cell_w, cell_h = _cell_size(seq, indices[0], thumb_width)
    font = _font(max(12, thumb_width // 16))
    grid = _row_image(seq, indices, cell_w, cell_h, columns, font, gap=8)
    title = _text_band(label, grid.width, _font(max(14, thumb_width // 12)))
    src = _text_band(f"source: {Path(source).name}  ({n} frames, fps {seq.fps if seq.fps else 'unknown'})",
                     grid.width, font, MUTED)
    sheet = _stack([title, src, grid])
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return {"out": str(out), "indices": indices, "num_frames": n, "fps": seq.fps, "label": label}


def _run_label(source: Path) -> str | None:
    run_json = Path(source) / "run.json" if Path(source).is_dir() else Path(source).parent / "run.json"
    if run_json.is_file():
        try:
            return json.loads(run_json.read_text()).get("label")
        except json.JSONDecodeError as exc:
            raise FrameSourceError(f"malformed {run_json}: {exc}") from exc
    return None


def make_compare(
    baseline: Path,
    generated: Path,
    out: Path,
    count: int = 8,
    baseline_label: str | None = None,
    generated_label: str | None = None,
    title: str | None = None,
    thumb_width: int = 256,
) -> dict:
    """Baseline row above generated row, sampled at the same normalised positions u = k / (count - 1).

    A row label not given is taken from the source's run.json "label"; with neither, refuse (no invented label).
    """
    if count < 2:
        raise ValueError(f"count must be at least 2 for a comparison, got {count}")
    positions = [k / (count - 1) for k in range(count)]
    rows = []
    meta = {}
    font = _font(max(12, thumb_width // 16))
    label_font = _font(max(14, thumb_width // 13))
    cell = None
    for role, source, label in (("baseline", baseline, baseline_label), ("generated", generated, generated_label)):
        label = label or _run_label(source)
        if not label:
            raise ValueError(f"no label for the {role} row: pass one, or give the source a run.json with a label")
        n = _count(source)
        indices = indices_at(n, positions)
        seq = _open(source, indices)
        if cell is None:
            cell = _cell_size(seq, indices[0], thumb_width)
        grid = _row_image(seq, indices, cell[0], cell[1], count, font, gap=8)
        rows.append(_text_band(f"{role}: {label}", grid.width, label_font))
        rows.append(grid)
        meta[role] = {"source": str(source), "label": label, "num_frames": n, "indices": indices}
    width = max(r.width for r in rows)
    head = [_text_band(title, width, _font(max(14, thumb_width // 12)))] if title else []
    pos = _text_band("columns at u = " + ", ".join(f"{u:.2f}" for u in positions), width, font, MUTED)
    sheet = _stack(head + [pos] + rows)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    meta["positions"] = positions
    meta["out"] = str(out)
    return meta


__all__ = [
    "EVIDENCE_LABELS",
    "check_evidence_label",
    "indices_at",
    "make_compare",
    "make_sheet",
    "sample_indices",
]
