"""Tests of the correspondence warp on images drawn at run time (each stamped SYNTHETIC TEST IMAGE).

The fast tests use hand-made matches; the `slow` ones load the real DINOv3 weights from the local cache
and run only with RUN_SLOW=1.
"""

from __future__ import annotations

import json
import os

import numpy as np
import pytest
import torch
from PIL import Image, ImageDraw

from generative_art.correspondence.match import Matches
from generative_art.correspondence.warp import WarpParams, crossfade_frame, flow_field, letterbox, warp_frame

_skip_slow = pytest.mark.skipif(os.environ.get("RUN_SLOW") != "1", reason="loads DINOv3 weights; set RUN_SLOW=1")


def slow(f):
    """Marked `slow` (select with -m slow) and skipped unless RUN_SLOW=1."""
    return pytest.mark.slow(_skip_slow(f))


def synthetic(w: int, h: int, seed: int) -> Image.Image:
    """Shapes and letters on a textured background, stamped as synthetic."""
    rng = np.random.default_rng(seed)
    base = (rng.random((h // 8 + 1, w // 8 + 1, 3)) * 80 + 60).astype(np.uint8)
    img = Image.fromarray(base).resize((w, h), Image.BICUBIC)
    d = ImageDraw.Draw(img)
    for _ in range(14):
        x, y = int(rng.integers(0, w - 60)), int(rng.integers(0, h - 60))
        s = int(rng.integers(20, 60))
        col = tuple(int(c) for c in rng.integers(0, 256, 3))
        if rng.random() < 0.5:
            d.ellipse([x, y, x + s, y + s], fill=col)
        else:
            d.rectangle([x, y, x + s, y + s // 2], fill=col)
        d.text((x + 4, y + 4), chr(65 + int(rng.integers(0, 26))), fill=(255, 255, 255))
    d.text((6, h - 14), "SYNTHETIC TEST IMAGE", fill=(255, 255, 0))
    return img


def known_matches(w: int, h: int, shift: tuple[float, float], margin: int = 64, spacing: int = 16):
    xs, ys = np.meshgrid(np.arange(margin, w - margin, spacing) + 0.5, np.arange(margin, h - margin, spacing) + 0.5)
    pa = np.stack([xs.ravel(), ys.ravel()], axis=1)
    return pa, pa + np.array(shift), np.full(len(pa), 0.8)


# --- endpoints ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("n_matches", ["many", "none"])
def test_endpoints_equal_inputs_exactly(n_matches):
    """t=0 gives A and t=1 gives B byte for byte (exact, not within a grey level), even under a large flow."""
    ca, _ = letterbox(synthetic(320, 240, 1), 320, 240)
    cb, _ = letterbox(synthetic(200, 300, 2), 320, 240)  # other aspect: letterboxed on the same canvas
    if n_matches == "many":
        pa, pb, s = known_matches(320, 240, (37.0, -21.0))
    else:
        pa, pb, s = np.zeros((0, 2)), np.zeros((0, 2)), np.zeros(0)
    p = WarpParams(sigma=30.0)
    f0, _ = warp_frame(ca, cb, pa, pb, s, 0.0, p)
    f1, _ = warp_frame(ca, cb, pa, pb, s, 1.0, p)
    assert np.array_equal(f0, ca)
    assert np.array_equal(f1, cb)
    # and the middle is neither
    fm, _ = warp_frame(ca, cb, pa, pb, s, 0.5, p)
    assert not np.array_equal(fm, ca) and not np.array_equal(fm, cb)


def test_letterbox_keeps_aspect_and_neutral_border():
    cb, lb = letterbox(synthetic(200, 300, 2), 320, 240)
    assert cb.shape == (240, 320, 3)
    assert (cb[:, :10] == 128).all() and (cb[:, -10:] == 128).all()  # pillar bars left and right
    corner = lb.apply(np.array([[200.0, 300.0]]))[0]
    assert abs(corner[0] - (320 - lb.ox)) <= 1 and abs(corner[1] - 240) <= 1


# --- the interpolated field ----------------------------------------------------------------------------------------


def test_known_translation_is_recovered_inside_and_decays_outside():
    w, h, shift = 400, 300, (24.0, -12.0)
    pa, pb, s = known_matches(w, h, shift, margin=100)
    field = flow_field(pa, pb - pa, s, w, h, sigma=20.0, lam=1.0, step=8).numpy()
    inner = field[120:180, 120:280].reshape(-1, 2)
    assert np.abs(inner - np.array(shift)).max() < 0.5
    # far from every anchor (corner > 4 sigma away) the field shrinks to ~zero
    assert np.linalg.norm(field[0:10, 0:10], axis=-1).max() < 0.05 * np.hypot(*shift)


def test_zero_matches_is_zero_field_and_a_crossfade():
    ca, _ = letterbox(synthetic(160, 120, 3), 160, 120)
    cb, _ = letterbox(synthetic(160, 120, 4), 160, 120)
    empty = np.zeros((0, 2))
    field = flow_field(empty, empty, np.zeros(0), 160, 120, 20.0, 1.0)
    assert torch.count_nonzero(field) == 0
    for t in (0.25, 0.5, 0.75):
        fr, _ = warp_frame(ca, cb, empty, empty, np.zeros(0), t, WarpParams())
        assert np.abs(fr.astype(int) - crossfade_frame(ca, cb, t).astype(int)).max() <= 1


def test_identity_matches_give_zero_flow():
    pa, _, s = known_matches(200, 200, (0, 0), margin=8)
    field = flow_field(pa, np.zeros_like(pa), s, 200, 200, 20.0, 1.0)
    assert torch.abs(field).max() == 0


def test_filtered_matches_drop_below_threshold():
    m = Matches(np.zeros((3, 2)), np.ones((3, 2)), np.array([0.9, 0.5, 0.1]), 10, 12, (2, 5), (3, 4), np.zeros(10))
    k = m.filtered(0.4)
    assert list(k.scores) == [0.9, 0.5] and k.n_mutual == 2 and k.mutual_fraction == pytest.approx(0.2)
    assert m.filtered(1.0).n_mutual == 0


# --- the CLI: zero matches must say so --------------------------------------------------------------------------


def test_cli_rejects_missing_input(tmp_path):
    from generative_art.correspondence.run import main

    with pytest.raises(SystemExit):
        main(["--a", str(tmp_path / "missing.png"), "--b", str(tmp_path / "missing.png"), "--out", str(tmp_path)])


# --- real features -------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def encoder():
    from generative_art.correspondence.match import load_encoder

    torch.set_num_threads(4)
    return load_encoder()


@slow
def test_real_features_recover_a_translation(encoder):
    from generative_art.correspondence.match import mutual_matches, patch_features

    big = synthetic(560, 400, 7)
    dx, dy = 48, 32  # 3 and 2 patches
    a = big.crop((0, 0, 512, 368))
    b = big.crop((dx, dy, dx + 512, dy + 368))  # content of A at (x, y) appears in B at (x - dx, y - dy)
    m = mutual_matches(patch_features(encoder, a, 512), patch_features(encoder, b, 512), a.size, b.size)
    assert m.mutual_fraction > 0.3
    k = m.filtered(0.3)
    field = flow_field(k.pts_a, k.pts_b - k.pts_a, k.scores, 512, 368, sigma=40.0, lam=1.0).numpy()
    overlap = field[dy + 32: 368 - 32, dx + 32: 512 - 32].reshape(-1, 2)
    err = np.linalg.norm(overlap - np.array([-dx, -dy]), axis=1)
    assert np.median(err) < 16, f"median error {np.median(err):.1f} px"


@slow
def test_real_features_identical_images_near_zero_flow(encoder):
    from generative_art.correspondence.match import mutual_matches, patch_features

    a = synthetic(384, 288, 9)
    m = mutual_matches(patch_features(encoder, a, 384), patch_features(encoder, a, 384), a.size, a.size)
    assert m.mutual_fraction > 0.95
    field = flow_field(m.pts_a, m.pts_b - m.pts_a, m.scores, 384, 288, 40.0, 1.0).numpy()
    assert np.median(np.linalg.norm(field, axis=-1)) < 1.0


@slow
def test_cli_zero_matches_falls_back_loudly(tmp_path, capsys):
    """With a threshold no cosine can reach, the run degrades to a crossfade and run.json says so."""
    from generative_art.correspondence.run import main

    synthetic(256, 192, 11).save(tmp_path / "a.png")
    synthetic(256, 192, 12).save(tmp_path / "b.png")
    out = tmp_path / "out"
    assert main(["--a", str(tmp_path / "a.png"), "--b", str(tmp_path / "b.png"), "--out", str(out),
                 "--frames", "5", "--min-score", "1.01", "--feature-long-side", "256", "--canvas-long-side", "256"]) == 0
    rec = json.loads((out / "run.json").read_text())
    assert rec["mode"] == "crossfade_fallback" and "no mutual matches" in rec["fallback_reason"]
    assert rec["kept_matches"]["n"] == 0 and rec["endpoints_exact"] is True
    assert "WARNING" in capsys.readouterr().err
    a = np.asarray(Image.open(out / "frame_0000.png"))
    b = np.asarray(Image.open(out / "frame_0004.png"))
    mid = np.asarray(Image.open(out / "frame_0002.png")).astype(int)
    assert np.abs(mid - crossfade_frame(a, b, 0.5).astype(int)).max() <= 1


# --- excluded patches ---------------------------------------------------------------------------------------------


def test_border_ring_and_invalid_patches_never_match():
    """Identical random features match every patch to itself, except those marked invalid on either side."""
    from generative_art.correspondence.match import mutual_matches, valid_patches

    g = torch.Generator().manual_seed(0)
    f = torch.nn.functional.normalize(torch.randn(6, 8, 32, generator=g), dim=-1)
    valid = valid_patches(np.ones((6, 8)), 0.5, border=1)
    assert valid.sum() == 4 * 6
    full = mutual_matches(f, f, (128, 96), (128, 96))
    assert full.n_mutual == 48 and np.allclose(full.pts_a, full.pts_b)
    m = mutual_matches(f, f, (128, 96), (128, 96), valid, None)
    assert m.n_mutual == 24 and np.allclose(m.pts_a, m.pts_b)
    inner = {(x, y) for x, y in m.pts_a}
    assert all(16 < x < 112 and 16 < y < 80 for x, y in inner)
    # a flat patch (contrast below the threshold) is excluded too
    c = np.ones((6, 8))
    c[3, 3] = 0.0
    assert mutual_matches(f, f, (128, 96), (128, 96), None, valid_patches(c, 0.5, 0)).n_mutual == 47


def test_midframe_of_a_known_translation_is_the_image_moved_half_way():
    """B is A moved by (16, 8); with the true matches, t=0.5 shows A moved by (8, 4) without a double image."""
    w, h, (dx, dy) = 320, 240, (16, 8)
    ca, _ = letterbox(synthetic(w, h, 5), w, h)
    cb = np.roll(ca, (dy, dx), axis=(0, 1))
    pa, pb, s = known_matches(w, h, (dx, dy), margin=24, spacing=8)
    mid, _ = warp_frame(ca, cb, pa, pb, s, 0.5, WarpParams(sigma=20.0))
    expect = np.roll(ca, (dy // 2, dx // 2), axis=(0, 1))
    inner = (slice(60, h - 60), slice(60, w - 60))
    err_warp = np.abs(mid[inner].astype(int) - expect[inner].astype(int)).mean()
    err_fade = np.abs(crossfade_frame(ca, cb, 0.5)[inner].astype(int) - expect[inner].astype(int)).mean()
    assert err_warp < 2.0, f"warp mid-frame off by {err_warp:.2f} grey levels on average"
    assert err_fade > 4 * err_warp + 2.0  # the crossfade's double image is far from it
