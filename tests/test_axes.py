"""Axes: encoder agreement, the year parser, grouped cross-validation and text-pair scores.

Fast tests build their data at run time; the `slow` one loads the real SigLIP 2 text tower (RUN_SLOW=1).
"""

import os

import numpy as np
import pytest

from generative_art.axes.agreement import chance_knn_overlap, linear_cka, mutual_knn_overlap
from generative_art.axes.concepts import axis_scores
from generative_art.axes.date import grouped_cv, groups_of, logo_folds, parse_year

_skip_slow = pytest.mark.skipif(os.environ.get("RUN_SLOW") != "1", reason="loads SigLIP 2 weights; set RUN_SLOW=1")


def _rng():
    return np.random.default_rng(7)


# --- year parser: the manifest's own strings ----------------------------------------------------------------------

@pytest.mark.parametrize("text,year", [
    ("1937-02-01 (originallyPublishedAt in the archive record)", 1937),
    ("circa 1650", 1650),
    ("circa 1775", 1775),
    ("2013-10-04 (as stated on Commons for this rendering)", 2013),
    ("1921-01-01T00:00:00.000Z", 1921),
    ("1910 (work, per file title); photograph 2015-12-10", 1910),
    ("1845 (per file title)", 1845),
    ("circa 325 CE", 325),
    ("1633", 1633),
    ("1910-1915", None), ("1910 - 1915 (dates vary)", None), ("1910–1915", None),
    ("latest 11th century", None),
    ("late 17th century", None),
    ("18th century or 19th century", None),
    ("11th century (writing) - 19th century (binding)", None),
    ("None", None), ("", None), (None, None), (1937, None), ("19", None), ("abcd", None), ("12345", None),
])
def test_parse_year(text, year):
    assert parse_year(text) == year


# --- grouped CV ------------------------------------------------------------------------------------------------------

def _records():
    recs = [{"id": f"v{i}", "parent_video_id": f"film{i % 3}"} for i in range(12)]
    recs += [{"id": f"s{i}", "parent_video_id": None} for i in range(5)]
    return recs


def test_groups_never_cross_folds():
    recs = _records()
    groups = groups_of(recs)
    folds = logo_folds(groups)
    assert len(folds) == len(set(groups)) == 3 + 5
    seen_test = []
    for tr, te in folds:
        gtr, gte = {groups[i] for i in tr}, {groups[i] for i in te}
        assert gtr.isdisjoint(gte)
        assert len(gte) == 1
        assert set(tr) | set(te) == set(range(len(recs)))
        seen_test.extend(te)
    assert sorted(seen_test) == list(range(len(recs)))
    # every frame of one film lands in the same test fold
    for f in ("film0", "film1", "film2"):
        idx = {i for i, r in enumerate(recs) if r["parent_video_id"] == f}
        assert any(idx == set(te) for _, te in folds)


def test_grouped_cv_learns_a_linear_signal_and_reports_baseline():
    rng = _rng()
    recs = [{"id": str(i), "parent_video_id": None} for i in range(40)]
    x = rng.normal(size=(40, 8))
    y = 1900 + 30 * x[:, 0]
    res = grouped_cv(x, y, groups_of(recs))
    assert res["mae_years"] < 0.5 * res["baseline_median_mae_years"]
    # a target unrelated to x does not beat the median by much
    res2 = grouped_cv(x, rng.permutation(y), groups_of(recs))
    assert res2["mae_years"] > 0.7 * res2["baseline_median_mae_years"]


# --- agreement -------------------------------------------------------------------------------------------------------

def test_cka_self_is_one_and_rotation_invariant():
    rng = _rng()
    a = rng.normal(size=(30, 12))
    q, _ = np.linalg.qr(rng.normal(size=(12, 12)))
    assert linear_cka(a, a) == pytest.approx(1.0)
    assert linear_cka(a, a @ q) == pytest.approx(1.0)
    assert linear_cka(a, 3.0 * a) == pytest.approx(1.0)
    assert linear_cka(a, rng.normal(size=(30, 12))) < 0.9


def test_mutual_knn_self_and_random():
    rng = _rng()
    a = rng.normal(size=(60, 16))
    q, _ = np.linalg.qr(rng.normal(size=(16, 16)))
    assert mutual_knn_overlap(a, a @ q, k=5) == pytest.approx(1.0)
    r = mutual_knn_overlap(a, rng.normal(size=(60, 16)), k=5)
    assert r < 4 * chance_knn_overlap(60, 5)
    with pytest.raises(ValueError):
        mutual_knn_overlap(a, a[:-1])


# --- text-pair axis --------------------------------------------------------------------------------------------------

def test_axis_score_flips_when_prompts_swap():
    rng = _rng()
    img, tp, tm = rng.normal(size=(10, 32)), rng.normal(size=32), rng.normal(size=32)
    s = axis_scores(img, tp, tm)
    np.testing.assert_allclose(axis_scores(img, tm, tp), -s)
    np.testing.assert_allclose(axis_scores(img, tp, tp), 0, atol=1e-12)
    u = img / np.linalg.norm(img, axis=1, keepdims=True)
    np.testing.assert_allclose(s, u @ (tp / np.linalg.norm(tp) - tm / np.linalg.norm(tm)))


@pytest.mark.slow
@_skip_slow
def test_siglip_text_axis_flips_on_real_model():
    from generative_art.axes.concepts import SiglipText
    from generative_art.embeddings.encoders import EncoderConfig
    from generative_art.archive.paths import repo_root_of_package

    cfg = EncoderConfig.load(repo_root_of_package() / "configs/encoders/siglip2_base_naflex.toml")
    t = SiglipText(cfg.model_id, cfg.revision).encode(["a photograph", "a painting", "a handwritten page"])
    np.testing.assert_allclose(np.linalg.norm(t, axis=1), 1, rtol=1e-5)
    img = t[2:3]
    assert axis_scores(img, t[0], t[1])[0] == pytest.approx(-axis_scores(img, t[1], t[0])[0])


def test_spearman_gives_tied_values_their_average_rank():
    from scipy.stats import spearmanr

    from generative_art.axes.date import _spearman

    a = [1937, 1937, 1937, 1948, 1948, 1650, 2013, 1937]
    b = [3.0, 1.0, 2.0, 5.0, 4.0, 0.5, 9.0, 2.0]
    assert abs(_spearman(a, b) - spearmanr(a, b).statistic) < 1e-12
