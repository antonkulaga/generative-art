"""Do different encoders see the archive the same way? Mutual k-NN overlap and linear CKA.

Mutual k-NN overlap (Huh et al. 2024, the Platonic Representation Hypothesis): for each image, the fraction of its
k nearest neighbours (cosine, itself excluded) that two encoders share, averaged over images. Linear CKA (Kornblith
et al. 2019) on column-centred feature matrices. Both compare row-aligned matrices: row i is the same image.
"""

from __future__ import annotations

import numpy as np


def knn_sets(x: np.ndarray, k: int) -> list[set[int]]:
    x = x / np.linalg.norm(x, axis=1, keepdims=True)
    s = x @ x.T
    np.fill_diagonal(s, -np.inf)
    # stable order: by similarity descending, ties by index
    order = np.argsort(-s, axis=1, kind="stable")
    return [set(map(int, row[:k])) for row in order]


def mutual_knn_overlap(a: np.ndarray, b: np.ndarray, k: int = 5) -> float:
    if a.shape[0] != b.shape[0]:
        raise ValueError("matrices must be row-aligned")
    if not 0 < k < a.shape[0]:
        raise ValueError("k must be in [1, n-1]")
    na, nb = knn_sets(a, k), knn_sets(b, k)
    return float(np.mean([len(p & q) / k for p, q in zip(na, nb)]))


def linear_cka(a: np.ndarray, b: np.ndarray) -> float:
    if a.shape[0] != b.shape[0]:
        raise ValueError("matrices must be row-aligned")
    a = np.asarray(a, np.float64) - np.asarray(a, np.float64).mean(0)
    b = np.asarray(b, np.float64) - np.asarray(b, np.float64).mean(0)
    hsic = np.linalg.norm(a.T @ b, "fro") ** 2
    return float(hsic / (np.linalg.norm(a.T @ a, "fro") * np.linalg.norm(b.T @ b, "fro")))


def chance_knn_overlap(n: int, k: int) -> float:
    """Expected overlap of two random k-subsets of the n-1 other images."""
    return k / (n - 1)


def agreement_table(mats: dict[str, np.ndarray], k: int = 5) -> dict:
    names = sorted(mats)
    n = next(iter(mats.values())).shape[0]
    pairs = {}
    for i, p in enumerate(names):
        for q in names[i + 1:]:
            pairs[f"{p}|{q}"] = {"mutual_knn": mutual_knn_overlap(mats[p], mats[q], k),
                                 "linear_cka": linear_cka(mats[p], mats[q])}
    return {"n": n, "k": k, "chance_mutual_knn": chance_knn_overlap(n, k), "pairs": pairs}
