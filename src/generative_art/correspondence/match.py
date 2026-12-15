"""Patch features from a frozen DINOv3 ViT and mutual-nearest-neighbour matches between two images.

Coordinates returned here are in each image's *original* pixel frame (x right, y down), patch centres.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from PIL import Image

MODEL_ID = "facebook/dinov3-vitl16-pretrain-lvd1689m"
IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


@dataclass
class Encoder:
    model: torch.nn.Module
    model_id: str
    revision: str  # resolved commit hash of the weights, or "unknown"
    patch_size: int
    num_register_tokens: int
    device: str


def _cached_revision(model_id: str) -> str | None:
    """Commit hash of the snapshot the local cache serves for config.json (transformers 5 no longer sets it)."""
    from huggingface_hub import try_to_load_from_cache

    p = try_to_load_from_cache(model_id, "config.json")
    if isinstance(p, str) and "/snapshots/" in p:
        return Path(p).parent.name
    return None


def load_encoder(model_id: str = MODEL_ID, device: str = "cpu") -> Encoder:
    """Load the frozen model from the local Hugging Face cache only (no network)."""
    from transformers import AutoModel

    model = AutoModel.from_pretrained(model_id, local_files_only=True).to(device).eval()
    cfg = model.config
    revision = getattr(cfg, "_commit_hash", None) or _cached_revision(model_id) or "unknown"
    return Encoder(
        model=model,
        model_id=model_id,
        revision=revision,
        patch_size=int(cfg.patch_size),
        num_register_tokens=int(getattr(cfg, "num_register_tokens", 0)),
        device=device,
    )


def feature_size(width: int, height: int, long_side: int, patch: int) -> tuple[int, int]:
    """Resize target keeping the aspect ratio, long side about `long_side`, both sides multiples of `patch`."""
    scale = long_side / max(width, height)
    w = max(patch, int(round(width * scale / patch)) * patch)
    h = max(patch, int(round(height * scale / patch)) * patch)
    return w, h


@torch.no_grad()
def patch_features(enc: Encoder, img: Image.Image, long_side: int = 768) -> torch.Tensor:
    """L2-normalised patch tokens, shape (gh, gw, C). No crop; aspect ratio kept up to rounding to the patch size."""
    w, h = feature_size(img.width, img.height, long_side, enc.patch_size)
    x = np.asarray(img.convert("RGB").resize((w, h), Image.BICUBIC), dtype=np.float32) / 255.0
    x = (x - np.array(IMAGENET_MEAN, dtype=np.float32)) / np.array(IMAGENET_STD, dtype=np.float32)
    x = torch.from_numpy(x).permute(2, 0, 1)[None].to(enc.device)
    out = enc.model(pixel_values=x).last_hidden_state[0]
    gh, gw = h // enc.patch_size, w // enc.patch_size
    skip = 1 + enc.num_register_tokens  # CLS, then the register tokens, then the patches in raster order
    tokens = out[skip:]
    if tokens.shape[0] != gh * gw:
        raise ValueError(f"expected {gh * gw} patch tokens after {skip} prefix tokens, got {tokens.shape[0]}")
    return torch.nn.functional.normalize(tokens.float(), dim=-1).reshape(gh, gw, -1).cpu()


def patch_contrast(img: Image.Image, long_side: int, patch: int) -> np.ndarray:
    """Standard deviation of grey levels (0..1) inside each patch, at the encoder's input size, shape (gh, gw)."""
    w, h = feature_size(img.width, img.height, long_side, patch)
    g = np.asarray(img.convert("L").resize((w, h), Image.BICUBIC), dtype=np.float64) / 255.0
    return g.reshape(h // patch, patch, w // patch, patch).std(axis=(1, 3))


def valid_patches(contrast: np.ndarray, min_contrast: float, border: int) -> np.ndarray:
    """Patches allowed to match: grey-level std >= min_contrast and not within `border` patches of the edge."""
    ok = contrast >= min_contrast
    if border > 0:
        ok[:border, :] = ok[-border:, :] = False
        ok[:, :border] = ok[:, -border:] = False
    return ok


def patch_centres(gh: int, gw: int, width: int, height: int) -> np.ndarray:
    """Patch centres of a gh x gw grid, in the original image's pixel frame, shape (gh*gw, 2) as (x, y)."""
    ys, xs = np.meshgrid(np.arange(gh), np.arange(gw), indexing="ij")
    cx = (xs.ravel() + 0.5) * width / gw
    cy = (ys.ravel() + 0.5) * height / gh
    return np.stack([cx, cy], axis=1).astype(np.float64)


@dataclass
class Matches:
    pts_a: np.ndarray  # (M, 2) x, y in A's original pixels
    pts_b: np.ndarray  # (M, 2) x, y in B's original pixels
    scores: np.ndarray  # (M,) cosine similarity of the mutual pair
    n_patches_a: int
    n_patches_b: int
    grid_a: tuple[int, int]  # (gh, gw)
    grid_b: tuple[int, int]
    best_scores_a: np.ndarray  # each valid A patch's best cosine to any valid B patch, mutual or not

    @property
    def n_mutual(self) -> int:
        return int(self.scores.shape[0])

    @property
    def mutual_fraction(self) -> float:
        """Mutual pairs over the smaller patch count: 1.0 means every patch of the smaller grid has a mutual partner."""
        return self.n_mutual / max(1, min(self.n_patches_a, self.n_patches_b))

    def filtered(self, min_score: float) -> "Matches":
        keep = self.scores >= min_score
        return Matches(
            self.pts_a[keep], self.pts_b[keep], self.scores[keep], self.n_patches_a, self.n_patches_b,
            self.grid_a, self.grid_b, self.best_scores_a,
        )


def mutual_matches(
    fa: torch.Tensor,
    fb: torch.Tensor,
    size_a: tuple[int, int],
    size_b: tuple[int, int],
    valid_a: np.ndarray | None = None,
    valid_b: np.ndarray | None = None,
) -> Matches:
    """Mutual nearest neighbours under cosine similarity. size_* are the original (width, height).

    valid_* (gh, gw) booleans, optional: patches marked False (e.g. flat black film borders) take part in no match.
    """
    gha, gwa, c = fa.shape
    ghb, gwb, _ = fb.shape
    a = fa.reshape(-1, c)
    b = fb.reshape(-1, c)
    sim = a @ b.T  # (Na, Nb), cosine since both are unit length
    if valid_a is not None:
        sim[~torch.as_tensor(valid_a.ravel()), :] = -2.0
    if valid_b is not None:
        sim[:, ~torch.as_tensor(valid_b.ravel())] = -2.0
    best_b = sim.argmax(dim=1)  # for each A patch
    best_a = sim.argmax(dim=0)  # for each B patch
    ia = torch.arange(a.shape[0])
    mutual = (best_a[best_b] == ia) & (sim[ia, best_b] > -2.0)
    ia = ia[mutual]
    ib = best_b[mutual]
    scores = sim[ia, ib].numpy().astype(np.float64)
    ca = patch_centres(gha, gwa, *size_a)
    cb = patch_centres(ghb, gwb, *size_b)
    order = np.argsort(-scores, kind="stable")
    return Matches(
        pts_a=ca[ia.numpy()][order],
        pts_b=cb[ib.numpy()][order],
        scores=scores[order],
        n_patches_a=a.shape[0],
        n_patches_b=b.shape[0],
        grid_a=(gha, gwa),
        grid_b=(ghb, gwb),
        best_scores_a=(lambda v: v[v > -2.0])(sim.max(dim=1).values.numpy().astype(np.float64)),
    )


def quantiles(x: np.ndarray, qs=(0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0)) -> dict[str, float] | None:
    if x.size == 0:
        return None
    return {f"q{int(q * 100):02d}": round(float(np.quantile(x, q)), 4) for q in qs}


def load_rgb(path: str | Path) -> Image.Image:
    return Image.open(path).convert("RGB")
