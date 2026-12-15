"""Fixed-seed 2D layout from a similarity matrix, for display only (never used for edges).

UMAP (precomputed cosine distance, fixed random_state) when n >= `UMAP_MIN_N`; else classical MDS computed in
closed form (deterministic); n <= 2 gets a fixed layout. The algorithm that ran is returned with the coordinates,
which are normalised to [0, 1] per axis. Signs of the MDS axes are fixed so the first non-zero coordinate is positive.
"""

from __future__ import annotations

import warnings

import numpy as np

UMAP_MIN_N = 30


def _normalise(xy: np.ndarray) -> np.ndarray:
    lo, hi = xy.min(axis=0), xy.max(axis=0)
    span = np.where(hi - lo > 0, hi - lo, 1.0)
    out = (xy - lo) / span
    out[:, hi - lo == 0] = 0.5
    return out


def classical_mds(dist: np.ndarray) -> np.ndarray:
    n = dist.shape[0]
    j = np.eye(n) - np.ones((n, n)) / n
    b = -0.5 * j @ (dist**2) @ j
    w, v = np.linalg.eigh((b + b.T) / 2)
    idx = np.argsort(w)[::-1][:2]
    xy = v[:, idx] * np.sqrt(np.clip(w[idx], 0, None))
    for c in range(xy.shape[1]):
        nz = np.flatnonzero(np.abs(xy[:, c]) > 1e-12)
        if nz.size and xy[nz[0], c] < 0:
            xy[:, c] *= -1
    return xy


def project(sim: np.ndarray, seed: int = 0) -> tuple[np.ndarray, str]:
    n = sim.shape[0]
    if n == 0:
        return np.zeros((0, 2)), "none"
    if n == 1:
        return np.array([[0.5, 0.5]]), "fixed"
    if n == 2:
        return np.array([[0.0, 0.5], [1.0, 0.5]]), "fixed"
    dist = np.clip(1.0 - sim, 0.0, 2.0)
    np.fill_diagonal(dist, 0.0)
    if n >= UMAP_MIN_N:
        import umap

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            xy = umap.UMAP(n_components=2, metric="precomputed", random_state=seed,
                           n_neighbors=min(15, n - 1)).fit_transform(dist)
        return _normalise(np.asarray(xy, dtype=np.float64)), "umap"
    return _normalise(classical_mds(dist)), "mds"
