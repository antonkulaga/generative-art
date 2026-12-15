"""Frozen image encoders behind one interface, and the embedding cache.

Two encoders, each described by a TOML file in `configs/encoders/`:

- `dinov3` (facebook/dinov3-vitl16-pretrain-lvd1689m): our own aspect-preserving preprocessing. The long side is
  resized to `max_side`, the short side to the nearest multiple of 16 of its scaled length; bicubic; ImageNet
  mean/std. No centre crop, no padding. Global vector = `pooler_output` (CLS after the final norm), L2-normalised.
- `siglip2` (google/siglip2-base-patch16-naflex): the model's NaFlex processor, which keeps the native aspect ratio
  within `max_num_patches` patches (no crop). Vector = `get_image_features`, L2-normalised.
- `ijepa` (facebook/ijepa_vith14_1k): the DINOv3-style long-side resize with patch 14, position embeddings
  interpolated to the resulting grid (`interpolate_pos_encoding=True`); no crop, no padding. Vector = mean of the
  final `last_hidden_state` patch tokens (I-JEPA has no CLS token), L2-normalised.

The model is loaded at the pinned `revision`; if it cannot load, `EncoderLoadError` names it. Nothing substitutes
another model.

Cache: one `.npy` per image under `<root>/cache/embeddings/<name>/<key>.npy`, with
key = sha256(image sha256 | model id | revision | sha256 of the canonical preprocessing JSON).
"""

from __future__ import annotations

import hashlib
import json
import tomllib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image


class EncoderLoadError(RuntimeError):
    pass


@dataclass(frozen=True)
class EncoderConfig:
    name: str
    model_id: str
    revision: str
    preprocessing: dict

    @classmethod
    def load(cls, path: str | Path) -> "EncoderConfig":
        d = tomllib.loads(Path(path).read_text(encoding="utf-8"))
        return cls(d["name"], d["model_id"], d["revision"], d["preprocessing"])

    @property
    def preprocessing_hash(self) -> str:
        return hashlib.sha256(json.dumps(self.preprocessing, sort_keys=True).encode()).hexdigest()

    def cache_key(self, image_sha256: str) -> str:
        s = "|".join([image_sha256, self.model_id, self.revision, self.preprocessing_hash])
        return hashlib.sha256(s.encode()).hexdigest()


def dinov3_resize_shape(w: int, h: int, max_side: int, patch: int) -> tuple[int, int]:
    """(width, height) after the DINOv3 resize: long side = max_side, short side rounded to a multiple of patch."""
    max_side = (max_side // patch) * patch
    scale = max_side / max(w, h)
    def r(x: int) -> int:
        return max(patch, int(round(x * scale / patch)) * patch)
    return (max_side, r(h)) if w >= h else (r(w), max_side)


class Encoder:
    """Loads lazily; `encode(img)` returns an L2-normalised float32 vector."""

    def __init__(self, cfg: EncoderConfig, device: str = "cpu"):
        self.cfg = cfg
        self.device = device
        self._model = None
        self._processor = None

    def _load(self) -> None:
        if self._model is not None:
            return
        import torch  # noqa: F401
        try:
            if self.cfg.preprocessing["kind"] == "dinov3_long_side":
                from transformers import AutoModel

                self._model = AutoModel.from_pretrained(self.cfg.model_id, revision=self.cfg.revision)
            elif self.cfg.preprocessing["kind"] == "siglip2_naflex":
                from transformers import AutoModel, AutoProcessor

                self._model = AutoModel.from_pretrained(self.cfg.model_id, revision=self.cfg.revision)
                self._processor = AutoProcessor.from_pretrained(self.cfg.model_id, revision=self.cfg.revision)
            elif self.cfg.preprocessing["kind"] == "ijepa_long_side":
                from transformers import IJepaModel

                self._model = IJepaModel.from_pretrained(self.cfg.model_id, revision=self.cfg.revision)
            else:
                raise EncoderLoadError(f"unknown preprocessing kind {self.cfg.preprocessing['kind']!r}")
        except EncoderLoadError:
            raise
        except Exception as e:
            raise EncoderLoadError(f"cannot load {self.cfg.model_id}@{self.cfg.revision}: {e!r}") from e
        self._model.eval().to(self.device)

    def encode(self, img: Image.Image) -> np.ndarray:
        import torch

        self._load()
        img = img.convert("RGB")
        p = self.cfg.preprocessing
        with torch.inference_mode():
            if p["kind"] in ("dinov3_long_side", "ijepa_long_side"):
                size = dinov3_resize_shape(img.width, img.height, p["max_side"], p["patch"])
                arr = np.asarray(img.resize(size, Image.BICUBIC), dtype=np.float32) / 255.0
                arr = (arr - np.array(p["mean"], np.float32)) / np.array(p["std"], np.float32)
                x = torch.from_numpy(arr.transpose(2, 0, 1)).unsqueeze(0).to(self.device)
                if p["kind"] == "dinov3_long_side":
                    v = self._model(pixel_values=x).pooler_output
                else:
                    v = self._model(pixel_values=x, interpolate_pos_encoding=True).last_hidden_state.mean(dim=1)
            else:
                inputs = self._processor(images=[img], return_tensors="pt", max_num_patches=p["max_num_patches"])
                inputs = {k: t.to(self.device) for k, t in inputs.items()}
                out = self._model.get_image_features(**inputs)
                v = out if isinstance(out, torch.Tensor) else out.pooler_output
        v = v[0].float().cpu().numpy()
        return (v / np.linalg.norm(v)).astype(np.float32)


class EmbeddingCache:
    """Disk cache of vectors; `get_or_compute` counts computations in `self.computed`."""

    def __init__(self, root: Path, cfg: EncoderConfig):
        self.dir = Path(root) / "cache" / "embeddings" / cfg.name
        self.cfg = cfg
        self.computed = 0
        self.hits = 0

    def path(self, image_sha256: str) -> Path:
        return self.dir / f"{self.cfg.cache_key(image_sha256)}.npy"

    def get(self, image_sha256: str) -> np.ndarray | None:
        p = self.path(image_sha256)
        return np.load(p) if p.is_file() else None

    def get_or_compute(self, image_sha256: str, compute) -> np.ndarray:
        v = self.get(image_sha256)
        if v is not None:
            self.hits += 1
            return v
        v = np.asarray(compute(), dtype=np.float32)
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.path(image_sha256).with_suffix(".tmp.npy")
        np.save(tmp, v)
        tmp.replace(self.path(image_sha256))
        self.computed += 1
        return v


def load_vectors(records: list[dict], root: Path, cfg: EncoderConfig) -> tuple[list[str], np.ndarray, list[str]]:
    """Cached vectors for records (sorted by id). Returns (ids, matrix, missing ids); never computes."""
    cache = EmbeddingCache(root, cfg)
    ids, vecs, missing = [], [], []
    for rec in sorted(records, key=lambda r: r["id"]):
        v = cache.get(rec["sha256"]) if rec["sha256"] else None
        if v is None:
            missing.append(rec["id"])
        else:
            ids.append(rec["id"])
            vecs.append(v)
    mat = np.stack(vecs) if vecs else np.zeros((0, 0), np.float32)
    return ids, mat, missing
