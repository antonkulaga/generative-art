"""A smooth displacement field from sparse matches, and a two-sided warp-and-blend between A and B.

Continuous coordinates: pixel (row i, column j) covers [j, j+1) x [i, i+1), its centre is (j+0.5, i+0.5).
Both images are first letterboxed on one neutral canvas, so the flow lives in canvas pixels.

At time t, every match i (a_i in A, b_i in B, displacement d_i = b_i - a_i) sits at p_i(t) = a_i + t*d_i.
The field D_t is the score-weighted Gaussian average of the d_i around the p_i(t), faded to zero where matches
are sparse:   S(y) = sum_i w_i k(y, p_i),   D_t(y) = [sum_i w_i k(y, p_i) d_i / S(y)] * (1 - exp(-S(y) / lam)).
Where matches are dense (S >> lam) the field is the local weighted mean; far from all matches it goes to zero.
Frame(t) = (1-t) * A(y - t D_t(y)) + t * B(y + (1-t) D_t(y)), so t=0 is A and t=1 is B with no displacement.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

NEUTRAL_GREY = 128


@dataclass
class Letterbox:
    scale: float
    ox: float
    oy: float

    def apply(self, pts: np.ndarray) -> np.ndarray:
        """Original image coordinates (x, y) -> canvas coordinates."""
        return pts * self.scale + np.array([self.ox, self.oy])


def canvas_size(width: int, height: int, long_side: int) -> tuple[int, int]:
    s = long_side / max(width, height)
    return max(1, round(width * s)), max(1, round(height * s))


def letterbox(img: Image.Image, cw: int, ch: int, fill: int = NEUTRAL_GREY) -> tuple[np.ndarray, Letterbox]:
    """Fit `img` inside a cw x ch canvas, centred, aspect kept, rest filled with neutral grey. Returns uint8 HxWx3."""
    s = min(cw / img.width, ch / img.height)
    w, h = max(1, round(img.width * s)), max(1, round(img.height * s))
    ox, oy = (cw - w) // 2, (ch - h) // 2
    canvas = Image.new("RGB", (cw, ch), (fill, fill, fill))
    canvas.paste(img.convert("RGB").resize((w, h), Image.BICUBIC), (ox, oy))
    # exact scale per axis differs by rounding; use the mean, error < 1 px
    sx, sy = w / img.width, h / img.height
    return np.asarray(canvas, dtype=np.uint8).copy(), Letterbox(scale=(sx + sy) / 2, ox=float(ox), oy=float(oy))


def flow_field(
    anchors: np.ndarray,
    disp: np.ndarray,
    weights: np.ndarray,
    width: int,
    height: int,
    sigma: float,
    lam: float,
    step: int = 8,
) -> torch.Tensor:
    """Dense (H, W, 2) displacement field in canvas pixels from sparse anchors (M, 2), displacements (M, 2), weights (M,).

    Computed on a coarse grid (one node per `step` pixels) and upsampled bilinearly. With no anchors it is zero.
    """
    if anchors.shape[0] == 0:
        return torch.zeros(height, width, 2, dtype=torch.float64)
    gw, gh = max(1, -(-width // step)), max(1, -(-height // step))
    xs = (torch.arange(gw, dtype=torch.float64) + 0.5) * width / gw
    ys = (torch.arange(gh, dtype=torch.float64) + 0.5) * height / gh
    yy, xx = torch.meshgrid(ys, xs, indexing="ij")
    nodes = torch.stack([xx.ravel(), yy.ravel()], dim=1)  # (N, 2)
    p = torch.as_tensor(anchors, dtype=torch.float64)
    d = torch.as_tensor(disp, dtype=torch.float64)
    w = torch.as_tensor(np.clip(weights, 0.0, None), dtype=torch.float64)
    d2 = torch.cdist(nodes, p) ** 2  # (N, M)
    k = torch.exp(-d2 / (2.0 * sigma * sigma)) * w[None, :]
    support = k.sum(dim=1, keepdim=True)  # summed match weight near each node
    mean = (k @ d) / support.clamp_min(1e-300)
    coarse = mean * (-torch.expm1(-support / lam))  # (N, 2): weighted mean, faded out where support << lam
    coarse = coarse.reshape(gh, gw, 2).permute(2, 0, 1)[None]
    dense = F.interpolate(coarse, size=(height, width), mode="bilinear", align_corners=False)
    return dense[0].permute(1, 2, 0).contiguous()


def _sample(img: torch.Tensor, pos: torch.Tensor) -> torch.Tensor:
    """Bilinear sample of img (1, 3, H, W) float64 at continuous positions pos (H, W, 2) given as (x, y)."""
    _, _, h, w = img.shape
    gx = 2.0 * pos[..., 0] / w - 1.0
    gy = 2.0 * pos[..., 1] / h - 1.0
    grid = torch.stack([gx, gy], dim=-1)[None]
    return F.grid_sample(img, grid, mode="bilinear", padding_mode="border", align_corners=False)


def _to_tensor(a: np.ndarray) -> torch.Tensor:
    return torch.from_numpy(a.astype(np.float64)).permute(2, 0, 1)[None]


def _to_uint8(t: torch.Tensor) -> np.ndarray:
    return t[0].permute(1, 2, 0).round().clamp(0, 255).to(torch.uint8).numpy()


def pixel_centres(width: int, height: int) -> torch.Tensor:
    ys, xs = torch.meshgrid(
        torch.arange(height, dtype=torch.float64) + 0.5, torch.arange(width, dtype=torch.float64) + 0.5, indexing="ij"
    )
    return torch.stack([xs, ys], dim=-1)


def crossfade_frame(ca: np.ndarray, cb: np.ndarray, t: float) -> np.ndarray:
    a, b = _to_tensor(ca), _to_tensor(cb)
    return _to_uint8((1.0 - t) * a + t * b)


@dataclass
class WarpParams:
    sigma: float = 40.0  # Gaussian radius of the field, canvas pixels
    lam: float = 1.0  # support scale: the field fades to zero where the summed match weight S << lam
    step: int = 8  # coarse grid spacing, canvas pixels


def warp_frame(
    ca: np.ndarray, cb: np.ndarray, pa: np.ndarray, pb: np.ndarray, scores: np.ndarray, t: float, params: WarpParams
) -> tuple[np.ndarray, torch.Tensor]:
    """One frame of the warp at time t. ca, cb: canvases (H, W, 3) uint8, same size. pa, pb: matches in canvas pixels.

    Returns the uint8 frame and the field D_t used for it.
    """
    if ca.shape != cb.shape:
        raise ValueError(f"canvases differ in shape: {ca.shape} vs {cb.shape}")
    h, w = ca.shape[:2]
    disp = pb - pa
    field = flow_field(pa + t * disp, disp, scores, w, h, params.sigma, params.lam, params.step)
    y = pixel_centres(w, h)
    a_t = _sample(_to_tensor(ca), y - t * field)
    b_t = _sample(_to_tensor(cb), y + (1.0 - t) * field)
    return _to_uint8((1.0 - t) * a_t + t * b_t), field
