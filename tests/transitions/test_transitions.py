"""Baseline crossfade, frame helpers and contact sheets, on synthetic images drawn at test time."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw
from typer.testing import CliRunner

from generative_art.transitions.baseline import LABEL, crossfade, crossfade_frames
from generative_art.transitions.cli import app
from generative_art.transitions.frames import (
    FrameSourceError,
    fit_image,
    load_frames,
    sha256_file,
    video_frame_count,
)
from generative_art.transitions.sheets import (
    check_evidence_label,
    indices_at,
    make_compare,
    make_sheet,
    sample_indices,
)

W, H = 64, 48


def _draw(size: tuple[int, int], seed: int) -> Image.Image:
    rng = np.random.default_rng(seed)
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w]
    arr = np.stack(
        [(xx * 255 // max(1, w - 1)), (yy * 255 // max(1, h - 1)), rng.integers(0, 256, (h, w))], axis=-1
    ).astype(np.uint8)
    img = Image.fromarray(arr)
    ImageDraw.Draw(img).ellipse((w // 4, h // 4, 3 * w // 4, 3 * h // 4), fill=(seed * 40 % 256, 10, 200))
    return img


@pytest.fixture
def images(tmp_path: Path) -> tuple[Path, Path]:
    a, b = tmp_path / "a.png", tmp_path / "b.png"
    _draw((160, 96), 1).save(a)  # landscape 5:3
    _draw((60, 140), 2).save(b)  # portrait 3:7
    return a, b


def _fitted(path: Path) -> np.ndarray:
    with Image.open(path) as im:
        return np.asarray(fit_image(im, W, H)[0])


def _png(path: Path) -> np.ndarray:
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))


# fit_image


@pytest.mark.parametrize("src", [(160, 96), (60, 140), (2000, 3), (3, 2000), (64, 48), (1, 1)])
def test_fit_preserves_aspect_and_never_crops(src):
    img = _draw(src, 3)
    canvas, box = fit_image(img, W, H, pad_color=(1, 2, 3))
    assert canvas.size == (W, H)
    assert 0 <= box.left and box.left + box.width <= W and 0 <= box.top and box.top + box.height <= H
    # one side fills the target; the scale differs from the source aspect by rounding only
    assert box.width == W or box.height == H
    scale = min(W / src[0], H / src[1])
    assert abs(box.width - src[0] * scale) <= 1 and abs(box.height - src[1] * scale) <= 1
    arr = np.asarray(canvas)
    inside = np.zeros((H, W), bool)
    inside[box.top : box.top + box.height, box.left : box.left + box.width] = True
    assert (arr[~inside] == (1, 2, 3)).all()  # everything outside the box is padding


def test_fit_rejects_bad_size():
    with pytest.raises(ValueError):
        fit_image(_draw((10, 10), 1), 0, 10)


def test_fit_composites_alpha_over_pad():
    img = Image.new("RGBA", (10, 10), (255, 0, 0, 0))
    canvas, _ = fit_image(img, 10, 10, pad_color=(0, 0, 255))
    assert (np.asarray(canvas) == (0, 0, 255)).all()


# crossfade


@pytest.mark.parametrize("n", [2, 3, 9])
def test_crossfade_endpoints_midpoint_and_files(images, tmp_path, n):
    a, b = images
    out = tmp_path / "out"
    rec = crossfade(a, b, out, num_frames=n, fps=12, width=W, height=H)
    fa, fb = _fitted(a), _fitted(b)
    frames = [_png(out / f"frame_{i:04d}.png") for i in range(n)]
    assert sorted(p.name for p in out.glob("frame_*.png")) == [f"frame_{i:04d}.png" for i in range(n)]
    assert np.array_equal(frames[0], fa)
    assert np.array_equal(frames[-1], fb)
    assert not np.array_equal(fa, fb)
    if n % 2 == 1:
        mean = (fa.astype(float) + fb.astype(float)) / 2
        assert np.abs(frames[n // 2].astype(float) - mean).max() <= 0.5
    # each frame lies between its endpoints, and the blend moves monotonically from a to b
    lo, hi = np.minimum(fa, fb), np.maximum(fa, fb)
    for f in frames:
        assert (f >= lo).all() and (f <= hi).all()
    dist = [np.abs(f.astype(int) - fa.astype(int)).sum() for f in frames]
    assert dist == sorted(dist)

    run = json.loads((out / "run.json").read_text())
    assert run == rec
    assert run["label"] == LABEL == "baseline crossfade (not model output)"
    assert run["num_frames"] == n and run["fps"] == 12
    assert [i["sha256"] for i in run["inputs"]] == [sha256_file(a), sha256_file(b)]
    assert [i["size"] for i in run["inputs"]] == [[160, 96], [60, 140]]
    assert run["outputs"]["frames"] == [str((out / f"frame_{i:04d}.png").resolve()) for i in range(n)]
    assert run["created_at"].endswith("Z")
    # placement boxes are those fit_image reports for the same inputs
    with Image.open(a) as ia, Image.open(b) as ib:
        assert [i["placement"] for i in run["inputs"]] == [
            fit_image(ia, W, H)[1].as_dict(),
            fit_image(ib, W, H)[1].as_dict(),
        ]
    # round trip PNG frames -> MP4 -> frame count
    assert video_frame_count(out / "clip.mp4") == n


def test_crossfade_identical_images_is_constant(images, tmp_path):
    a, _ = images
    crossfade(a, a, tmp_path / "o", num_frames=5, fps=10, width=W, height=H)
    fa = _fitted(a)
    for i in range(5):
        assert np.array_equal(_png(tmp_path / "o" / f"frame_{i:04d}.png"), fa)


def test_crossfade_refuses_missing_input_and_bad_counts(images, tmp_path):
    a, _ = images
    with pytest.raises(FrameSourceError, match="not found"):
        crossfade(a, tmp_path / "nope.png", tmp_path / "o", 4, 10, W, H)
    with pytest.raises(ValueError):
        crossfade_frames(np.zeros((2, 2, 3), np.uint8), np.zeros((2, 2, 3), np.uint8), 1)
    with pytest.raises(ValueError, match="even"):
        crossfade(a, a, tmp_path / "odd", 3, 10, 63, 48)


def test_crossfade_refuses_to_mix_with_old_run(images, tmp_path):
    a, b = images
    out = tmp_path / "o"
    crossfade(a, b, out, 6, 10, W, H)
    with pytest.raises(FileExistsError):
        crossfade(a, b, out, 3, 10, W, H)
    crossfade(a, b, out, 3, 10, W, H, overwrite=True)
    assert load_frames(out).count == 3  # no tail of the 6-frame run left behind


# frames


def test_load_frames_refuses_empty_dir_gap_and_missing(tmp_path):
    (tmp_path / "empty").mkdir()
    with pytest.raises(FrameSourceError, match="no frame_"):
        load_frames(tmp_path / "empty")
    with pytest.raises(FrameSourceError, match="not found"):
        load_frames(tmp_path / "missing")
    gap = tmp_path / "gap"
    gap.mkdir()
    for i in (0, 2):
        _draw((8, 8), i).save(gap / f"frame_{i:04d}.png")
    with pytest.raises(FrameSourceError, match="missing"):
        load_frames(gap)
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a video")
    with pytest.raises(FrameSourceError, match="cannot decode"):
        load_frames(bad)


# sheets


@pytest.mark.parametrize("n,count", [(48, 8), (2, 8), (9, 3), (1, 4), (100, 2), (7, 7)])
def test_sample_indices_include_ends_and_are_even(n, count):
    idx = sample_indices(n, count)
    assert idx[0] == 0 and idx[-1] == n - 1
    assert idx == sorted(set(idx))
    assert len(idx) == min(n, count)
    if len(idx) > 2:
        steps = np.diff(idx)
        assert steps.max() - steps.min() <= 1


def test_indices_at_same_positions_for_different_lengths():
    pos = [k / 4 for k in range(5)]
    assert indices_at(9, pos) == [0, 2, 4, 6, 8]
    assert indices_at(17, pos) == [0, 4, 8, 12, 16]


def test_evidence_label_is_required():
    assert check_evidence_label("model output: run 3") == "model output"
    assert check_evidence_label("concept visualization") == "concept visualization"
    with pytest.raises(ValueError):
        check_evidence_label("my nice clip")


def test_sheet_from_dir_and_mp4(images, tmp_path):
    a, b = images
    out = tmp_path / "o"
    crossfade(a, b, out, num_frames=10, fps=5, width=W, height=H)
    meta = make_sheet(out, tmp_path / "s1.png", "prototype capture: test", count=4, thumb_width=64)
    assert meta["indices"] == [0, 3, 6, 9] and meta["fps"] == 5
    meta2 = make_sheet(out / "clip.mp4", tmp_path / "s2.png", "prototype capture: test", count=4, thumb_width=64)
    assert meta2["indices"] == meta["indices"] and meta2["num_frames"] == 10
    with Image.open(tmp_path / "s1.png") as s:
        assert s.width >= 4 * 64
    with pytest.raises(ValueError):
        make_sheet(out, tmp_path / "s3.png", "no evidence label", count=4)
    (tmp_path / "empty").mkdir()
    with pytest.raises(FrameSourceError):
        make_sheet(tmp_path / "empty", tmp_path / "s4.png", "model output", count=4)
    assert not (tmp_path / "s4.png").exists()


def test_compare_rows_use_same_positions(images, tmp_path):
    a, b = images
    crossfade(a, b, tmp_path / "base", num_frames=9, fps=8, width=W, height=H)
    crossfade(b, a, tmp_path / "gen", num_frames=17, fps=8, width=W, height=H)
    meta = make_compare(tmp_path / "base", tmp_path / "gen", tmp_path / "c.png", count=5,
                        generated_label="concept visualization: stand-in", thumb_width=64)
    assert meta["baseline"]["indices"] == [0, 2, 4, 6, 8]
    assert meta["generated"]["indices"] == [0, 4, 8, 12, 16]
    assert meta["baseline"]["label"] == LABEL  # taken from run.json
    assert (tmp_path / "c.png").is_file()


def test_compare_refuses_without_label(images, tmp_path):
    a, b = images
    crossfade(a, b, tmp_path / "base", num_frames=3, fps=8, width=W, height=H)
    gen = tmp_path / "gen"
    gen.mkdir()
    for i in range(3):
        _draw((W, H), i).save(gen / f"frame_{i:04d}.png")
    with pytest.raises(ValueError, match="no label"):
        make_compare(tmp_path / "base", gen, tmp_path / "c.png", count=3)


# CLI


def test_cli_end_to_end(images, tmp_path):
    a, b = images
    r = CliRunner()
    res = r.invoke(app, ["crossfade", str(a), str(b), "--out-dir", str(tmp_path / "o"), "--num-frames", "5",
                         "--fps", "10", "--height", str(H), "--width", str(W)])
    assert res.exit_code == 0, res.output
    res = r.invoke(app, ["sheet", str(tmp_path / "o" / "clip.mp4"), "--out", str(tmp_path / "s.png"),
                         "--count", "3", "--label", "concept visualization: cli"])
    assert res.exit_code == 0, res.output
    res = r.invoke(app, ["compare", "--baseline", str(tmp_path / "o"), "--generated", str(tmp_path / "o"),
                         "--out", str(tmp_path / "c.png"), "--count", "3"])
    assert res.exit_code == 0, res.output
    res = r.invoke(app, ["sheet", str(tmp_path / "nope"), "--out", str(tmp_path / "x.png"), "--label", "model output"])
    assert res.exit_code == 2 and "not found" in res.output
