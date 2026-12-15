"""Shared frame helpers: aspect-preserving fit, reading and writing frame sequences.

Baseline and generated clips go through the same `fit_image`, so they share geometry. Readers refuse loudly
(`FrameSourceError`, with the reason) instead of returning an empty or substituted sequence.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image

WHITE: tuple[int, int, int] = (255, 255, 255)
FRAME_PATTERN = re.compile(r"^frame_(\d+)\.png$")
VIDEO_SUFFIXES = (".mp4", ".mov", ".mkv", ".webm", ".avi")


class FrameSourceError(Exception):
    """A frame source that cannot be read: missing, empty, malformed or undecodable. The message says which."""


@dataclass(frozen=True)
class Placement:
    """Where the fitted image sits inside the padded canvas, in canvas pixels."""

    left: int
    top: int
    width: int
    height: int

    def as_dict(self) -> dict[str, int]:
        return asdict(self)


def fit_image(
    img: Image.Image,
    width: int,
    height: int,
    pad_color: tuple[int, int, int] = WHITE,
    resample: Image.Resampling = Image.Resampling.LANCZOS,
) -> tuple[Image.Image, Placement]:
    """Scale `img` to fit inside width x height without cropping, centre it, pad the rest with `pad_color`.

    Returns the RGB canvas and the placement box of the scaled image. Transparency is composited over
    `pad_color`. The scaled side lengths are rounded and never below one pixel.
    """
    if width < 1 or height < 1:
        raise ValueError(f"target size must be positive, got {width}x{height}")
    src_w, src_h = img.size
    if src_w < 1 or src_h < 1:
        raise ValueError(f"source image has no pixels ({src_w}x{src_h})")
    if img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        flat = Image.new("RGB", rgba.size, pad_color)
        flat.paste(rgba, mask=rgba.getchannel("A"))
        img = flat
    else:
        img = img.convert("RGB")
    scale = min(width / src_w, height / src_h)
    new_w = min(width, max(1, round(src_w * scale)))
    new_h = min(height, max(1, round(src_h * scale)))
    scaled = img if (new_w, new_h) == (src_w, src_h) else img.resize((new_w, new_h), resample=resample)
    left = (width - new_w) // 2
    top = (height - new_h) // 2
    canvas = Image.new("RGB", (width, height), pad_color)
    canvas.paste(scaled, (left, top))
    return canvas, Placement(left=left, top=top, width=new_w, height=new_h)


def open_image(path: Path) -> Image.Image:
    """Open an image file fully, or raise FrameSourceError with the reason."""
    path = Path(path)
    if not path.exists():
        raise FrameSourceError(f"image not found: {path}")
    if not path.is_file():
        raise FrameSourceError(f"not a file: {path}")
    try:
        with Image.open(path) as im:
            im.load()
            return im.copy()
    except Exception as exc:  # Pillow raises several types for undecodable input
        raise FrameSourceError(f"cannot decode image {path}: {type(exc).__name__}: {exc}") from exc


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def frame_name(index: int) -> str:
    return f"frame_{index:04d}.png"


def write_mp4(frames: list[np.ndarray], path: Path, fps: float) -> None:
    """Write RGB uint8 frames (all the same size, even sides) to an H.264 MP4 through imageio-ffmpeg.

    yuv420p needs even sides; odd sides are refused rather than silently resized.
    """
    if not frames:
        raise ValueError("no frames to write")
    h, w = frames[0].shape[:2]
    if w % 2 or h % 2:
        raise ValueError(f"MP4 (yuv420p) needs even width and height, got {w}x{h}")
    writer = imageio_ffmpeg.write_frames(
        str(path),
        (w, h),
        fps=fps,
        codec="libx264",
        pix_fmt_in="rgb24",
        pix_fmt_out="yuv420p",
        macro_block_size=1,
        quality=8,
        ffmpeg_log_level="error",
    )
    writer.send(None)
    try:
        for i, frame in enumerate(frames):
            if frame.shape != (h, w, 3) or frame.dtype != np.uint8:
                raise ValueError(f"frame {i} has shape {frame.shape} {frame.dtype}, expected {(h, w, 3)} uint8")
            writer.send(np.ascontiguousarray(frame))
    finally:
        writer.close()


@dataclass
class FrameSequence:
    """An ordered sequence of frames. `fps` is None when the source does not state it (unknown, not assumed)."""

    source: Path
    kind: str  # "directory" or "video"
    count: int
    fps: float | None
    _paths: list[Path] | None = None
    _frames: dict[int, np.ndarray] | None = None

    def get(self, index: int) -> np.ndarray:
        if not 0 <= index < self.count:
            raise IndexError(f"frame {index} out of range 0..{self.count - 1}")
        if self._paths is not None:
            return np.asarray(open_image(self._paths[index]).convert("RGB"))
        assert self._frames is not None
        if index not in self._frames:
            raise IndexError(f"frame {index} was not decoded (decode it with load_frames(keep=...))")
        return self._frames[index]

    def timestamp(self, index: int) -> float | None:
        return None if self.fps is None else index / self.fps


def _read_fps_from_run_json(directory: Path) -> float | None:
    run_json = directory / "run.json"
    if not run_json.is_file():
        return None
    try:
        fps = json.loads(run_json.read_text()).get("fps")
    except (json.JSONDecodeError, AttributeError) as exc:
        raise FrameSourceError(f"malformed {run_json}: {exc}") from exc
    return float(fps) if fps is not None else None


def load_frames(source: Path, keep: set[int] | None = None) -> FrameSequence:
    """Open a frame directory (frame_0000.png ...) or a video file.

    A directory must hold frame_NNNN.png files numbered 0..n-1 without gaps; its fps comes from a run.json beside
    them, else it is unknown. A video is decoded once; only the indices in `keep` are held in memory (all when
    `keep` is None). Raises FrameSourceError on a missing path, an empty directory, a gap, or an undecodable video.
    """
    source = Path(source)
    if not source.exists():
        raise FrameSourceError(f"frame source not found: {source}")
    if source.is_dir():
        found: dict[int, Path] = {}
        for p in sorted(source.iterdir()):
            m = FRAME_PATTERN.match(p.name)
            if m:
                idx = int(m.group(1))
                if idx in found:
                    raise FrameSourceError(f"duplicate frame index {idx} in {source}: {found[idx].name}, {p.name}")
                found[idx] = p
        if not found:
            raise FrameSourceError(f"no frame_NNNN.png files in directory {source}")
        expected = list(range(len(found)))
        if sorted(found) != expected:
            missing = sorted(set(expected) - set(found))[:5]
            raise FrameSourceError(f"frame numbering in {source} is not 0..{len(found) - 1}; missing e.g. {missing}")
        paths = [found[i] for i in expected]
        return FrameSequence(source, "directory", len(paths), _read_fps_from_run_json(source), _paths=paths)
    if source.suffix.lower() not in VIDEO_SUFFIXES:
        raise FrameSourceError(f"not a frame directory or a video ({', '.join(VIDEO_SUFFIXES)}): {source}")
    try:
        reader = imageio_ffmpeg.read_frames(str(source), pix_fmt="rgb24")
        meta = reader.__next__()
        w, h = meta["size"]
        fps = meta.get("fps")
        frames: dict[int, np.ndarray] = {}
        n = 0
        for raw in reader:
            if keep is None or n in keep:
                frames[n] = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3).copy()
            n += 1
    except FrameSourceError:
        raise
    except Exception as exc:
        raise FrameSourceError(f"cannot decode video {source}: {type(exc).__name__}: {exc}") from exc
    if n == 0:
        raise FrameSourceError(f"video {source} decoded to zero frames")
    return FrameSequence(source, "video", n, float(fps) if fps else None, _frames=frames)


def video_frame_count(path: Path) -> int:
    """Number of frames in a video, by decoding it (container metadata is not trusted)."""
    return load_frames(path, keep=set()).count
