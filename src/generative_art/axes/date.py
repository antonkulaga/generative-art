"""A date axis: ridge regression from frozen embeddings to a parsed year, under grouped cross-validation.

Groups: all frames of one `parent_video_id` form one group; every other record is its own group. Folds are
leave-one-group-out, so no film has frames on both sides. The ridge strength is chosen inside each training fold
by an inner leave-one-group-out over a fixed grid. The baseline predicts the training fold's median year.
"""

from __future__ import annotations

import re

import numpy as np

_YEAR = re.compile(r"^\s*(?:c(?:irca|a)?\.?\s+)?(\d{3,4})(?:\s*(?:CE|AD))?(?!\s*[-–]\s*\d{3,4}\b)(?=$|[\s\-T(;,])")


def parse_year(text) -> int | None:
    """The year a free-text date names, when it names one; centuries, ranges and junk give None.

    A leading 3-4 digit year counts ("1937-02-01 ...", "circa 1650", "circa 325 CE", "1910 (work...); photograph
    2015" takes the work's 1910). Anything that starts otherwise ("late 17th century", "18th or 19th century",
    "latest 11th century", "None", "") is not a single year and gives None.
    """
    if not isinstance(text, str):
        return None
    m = _YEAR.match(text)
    if not m:
        return None
    y = int(m.group(1))
    return y if 1 <= y <= 2100 else None


def groups_of(records: list[dict]) -> list[str]:
    return [f"video:{r['parent_video_id']}" if r.get("parent_video_id") else f"record:{r['id']}" for r in records]


def logo_folds(groups: list[str]) -> list[tuple[np.ndarray, np.ndarray]]:
    """Leave-one-group-out (train idx, test idx), groups in sorted order."""
    g = np.asarray(groups)
    return [(np.flatnonzero(g != u), np.flatnonzero(g == u)) for u in sorted(set(groups))]


ALPHAS = (0.01, 0.1, 1.0, 10.0, 100.0)


def _ridge_fit(x: np.ndarray, y: np.ndarray, alpha: float) -> tuple[np.ndarray, float]:
    xm, ym = x.mean(0), y.mean()
    xc = x - xm
    # dual form: n is small, d large
    k = xc @ xc.T
    a = np.linalg.solve(k + alpha * np.eye(len(k)), y - ym)
    w = xc.T @ a
    return w, float(ym - xm @ w)


def _choose_alpha(x, y, groups) -> float:
    best, best_err = ALPHAS[0], np.inf
    for alpha in ALPHAS:
        errs = []
        for tr, te in logo_folds(groups):
            w, b = _ridge_fit(x[tr], y[tr], alpha)
            errs.extend(np.abs(x[te] @ w + b - y[te]))
        if np.mean(errs) < best_err:
            best, best_err = alpha, float(np.mean(errs))
    return best


def grouped_cv(x: np.ndarray, y: np.ndarray, groups: list[str]) -> dict:
    """Out-of-fold predictions, MAE against the median baseline, and the alphas chosen."""
    pred = np.full(len(y), np.nan)
    base = np.full(len(y), np.nan)
    alphas = []
    for tr, te in logo_folds(groups):
        gtr = [groups[i] for i in tr]
        alpha = _choose_alpha(x[tr], y[tr], gtr) if len(set(gtr)) > 2 else 1.0
        alphas.append(alpha)
        w, b = _ridge_fit(x[tr], y[tr], alpha)
        pred[te] = x[te] @ w + b
        base[te] = np.median(y[tr])
    return {
        "n": int(len(y)), "groups": len(set(groups)),
        "mae_years": float(np.mean(np.abs(pred - y))),
        "baseline_median_mae_years": float(np.mean(np.abs(base - y))),
        "spearman": _spearman(pred, y),
        "alphas_chosen": {str(a): alphas.count(a) for a in sorted(set(alphas))},
        "pred": pred,
    }


def _spearman(a, b) -> float:
    """Spearman's rho with tied values given their average rank (59 dates hold only 19 distinct years; a double
    argsort broke ties by position and moved rho)."""
    from scipy.stats import rankdata

    return float(np.corrcoef(rankdata(a), rankdata(b))[0, 1])


def fit_full(x, y, groups) -> tuple[np.ndarray, float, float]:
    alpha = _choose_alpha(x, y, groups)
    w, b = _ridge_fit(x, y, alpha)
    return w, b, alpha
