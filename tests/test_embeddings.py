import os
from pathlib import Path

import numpy as np

import pytest
from PIL import Image

from generative_art.embeddings.encoders import (
    EmbeddingCache,
    Encoder,
    EncoderConfig,
    EncoderLoadError,
    dinov3_resize_shape,
)

CONFIGS = Path(__file__).resolve().parents[1] / "configs" / "encoders"


def test_cache_hit_does_not_recompute(tmp_path):
    cfg = EncoderConfig("t", "m/t", "rev1", {"kind": "x", "a": 1})
    cache = EmbeddingCache(tmp_path, cfg)
    calls = []
    def compute():
        calls.append(1)
        return np.arange(4, dtype=np.float32)
    a = cache.get_or_compute("abc", compute)
    b = EmbeddingCache(tmp_path, cfg).get_or_compute("abc", compute)
    assert len(calls) == 1 and np.array_equal(a, b)


def test_cache_key_depends_on_every_part():
    base = EncoderConfig("t", "m/t", "rev1", {"kind": "x", "a": 1})
    keys = {
        base.cache_key("abc"),
        base.cache_key("abd"),
        EncoderConfig("t", "m/u", "rev1", {"kind": "x", "a": 1}).cache_key("abc"),
        EncoderConfig("t", "m/t", "rev2", {"kind": "x", "a": 1}).cache_key("abc"),
        EncoderConfig("t", "m/t", "rev1", {"kind": "x", "a": 2}).cache_key("abc"),
    }
    assert len(keys) == 5
    assert base.cache_key("abc") == EncoderConfig("t", "m/t", "rev1", {"a": 1, "kind": "x"}).cache_key("abc")


@pytest.mark.parametrize("w,h", [(720, 576), (576, 720), (1000, 100), (16, 16)])
def test_dinov3_resize_preserves_aspect_to_a_patch(w, h):
    rw, rh = dinov3_resize_shape(w, h, 448, 16)
    assert rw % 16 == 0 and rh % 16 == 0 and max(rw, rh) == 448
    scale = 448 / max(w, h)
    assert abs(min(rw, rh) - min(w, h) * scale) <= 8 or min(rw, rh) == 16


def test_unknown_model_fails_loudly():
    enc = Encoder(EncoderConfig("t", "no-such-org/no-such-model", "main", {"kind": "dinov3_long_side"}))
    with pytest.raises(EncoderLoadError, match="no-such-org/no-such-model"):
        enc.encode(Image.new("RGB", (32, 32)))


@pytest.mark.skipif(os.environ.get("GENART_SLOW") != "1", reason="real encoders; set GENART_SLOW=1")
@pytest.mark.parametrize("cfg_name", ["dinov3_vitl16.toml", "siglip2_base_naflex.toml"])
def test_real_encoder_unit_norm_and_similarity(cfg_name):
    enc = Encoder(EncoderConfig.load(CONFIGS / cfg_name))
    rng = np.random.default_rng(0)
    base = rng.integers(0, 255, (120, 200, 3), dtype=np.uint8)
    a = enc.encode(Image.fromarray(base))
    b = enc.encode(Image.fromarray(np.clip(base.astype(int) + 3, 0, 255).astype(np.uint8)))
    c = enc.encode(Image.fromarray(np.full((120, 200, 3), (200, 30, 30), np.uint8)))
    assert abs(np.linalg.norm(a) - 1) < 1e-4
    assert a @ b > a @ c
