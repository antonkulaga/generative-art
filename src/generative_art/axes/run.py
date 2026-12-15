"""Axes over the archive's ready records, for the viewer.

    uv run python -m generative_art.axes.run --manifest M --out outputs/axes/axes.json [--root ROOT] [--k 5]

Reads cached vectors only (DINOv3, SigLIP 2, I-JEPA) and refuses while any encoder lacks a ready record. Computes
encoder agreement (mutual k-NN overlap, linear CKA), the text-pair concept axes with a strip per axis, the grouped
cross-validated date regression per encoder and for the concatenation, and the correlations between all axes.
Writes axes.json and the strips beside it. Every score is model output.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

from generative_art.archive.manifest import read_manifest, resolve_local, usable
from generative_art.archive.paths import repo_root_of_package, resolve_root
from generative_art.axes.agreement import agreement_table
from generative_art.axes.concepts import DEFAULT_AXES, SiglipText, axis_scores, strip
from generative_art.axes.date import fit_full, groups_of, grouped_cv, parse_year
from generative_art.embeddings.encoders import EncoderConfig, load_vectors

ENCODERS = ("dinov3_vitl16.toml", "siglip2_base_naflex.toml", "ijepa_vith14.toml")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--root", default=None)
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--strip-n", type=int, default=6)
    args = ap.parse_args(argv)

    import torch

    torch.set_num_threads(int(os.environ.get("OMP_NUM_THREADS", "4")))
    root = resolve_root(args.root)
    records, report = read_manifest(args.manifest, root)
    recs = sorted(usable(records, report), key=lambda r: r["id"])
    ids = [r["id"] for r in recs]
    cfg_dir = repo_root_of_package() / "configs" / "encoders"
    cfgs, mats = {}, {}
    for f in ENCODERS:
        cfg = EncoderConfig.load(cfg_dir / f)
        got, mat, missing = load_vectors(recs, root, cfg)
        if missing:
            print(f"refusing: {cfg.name} has no cached vector for {len(missing)} ready records "
                  f"(first: {missing[0]}); run generative_art.embeddings.extract with {f}", file=sys.stderr)
            return 2
        assert got == ids
        cfgs[cfg.name], mats[cfg.name] = cfg, mat
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    agreement = agreement_table(mats, k=args.k)

    # concept axes
    sc = cfgs["siglip2"]
    text = SiglipText(sc.model_id, sc.revision)
    axes, directions = [], {}
    for ax in DEFAULT_AXES:
        tp, tm = text.encode([ax.plus, ax.minus])
        s = axis_scores(mats["siglip2"], tp, tm)
        directions[ax.name] = tp - tm
        order = np.argsort(-s, kind="stable")
        top, bot = order[: args.strip_n], order[::-1][: args.strip_n]
        png = out.parent / f"strip_{ax.name}.png"
        strip([resolve_local(recs[i], root) for i in top], [resolve_local(recs[i], root) for i in bot],
              f"Model output: SigLIP 2 text-defined axis, \"{ax.plus}\" minus \"{ax.minus}\"",
              s[top], s[bot], png)
        axes.append({"name": ax.name, "kind": "text-pair",
                     "definition": {"encoder": "siglip2", "model_id": sc.model_id, "revision": sc.revision,
                                    "plus": ax.plus, "minus": ax.minus,
                                    "score": "cos(img, plus) - cos(img, minus)"},
                     "scores": [round(float(v), 6) for v in s], "evidence": "model output",
                     "strip": str(png), "top": [ids[i] for i in top], "bottom": [ids[i] for i in bot]})

    # date axis
    years = [parse_year(r.get("date_or_version")) for r in recs]
    have = np.array([y is not None for y in years])
    y = np.array([yy for yy in years if yy is not None], float)
    groups = [g for g, h in zip(groups_of(recs), have) if h]
    feats = dict(mats)
    feats["concat"] = np.concatenate([mats[n] for n in sorted(mats)], axis=1)
    date_cv = {"parsed_years": int(have.sum()), "unparsed": [ids[i] for i in np.flatnonzero(~have)],
               "grouping": "leave-one-group-out; group = parent_video_id, else the record", "per_features": {}}
    preds = {}
    for name in sorted(feats):
        res = grouped_cv(feats[name][have], y, groups)
        preds[name] = res.pop("pred")
        date_cv["per_features"][name] = res
    best = min(date_cv["per_features"], key=lambda n: date_cv["per_features"][n]["mae_years"])
    w, b, alpha = fit_full(feats[best][have], y, groups)
    score = feats[best] @ w + b
    score[have] = preds[best]  # out-of-fold where a year is known; full fit only for unparsed records
    date_cv["axis_features"] = best
    bcv = date_cv["per_features"][best]
    date_cv["beats_baseline"] = bool(bcv["mae_years"] < bcv["baseline_median_mae_years"])
    axes.append({"name": "predicted_year", "kind": "regression",
                 "definition": {"features": best, "target": "year parsed from date_or_version",
                                "scores": "out-of-fold grouped-CV prediction where a year parsed; "
                                          f"full-data ridge (alpha {alpha}) prediction otherwise",
                                "cv_mae_years": date_cv["per_features"][best]["mae_years"],
                                "baseline_median_mae_years": date_cv["per_features"][best]["baseline_median_mae_years"]},
                 "scores": [round(float(v), 3) for v in score], "evidence": "model output",
                 "failed": not date_cv["beats_baseline"],
                 "note": None if date_cv["beats_baseline"] else
                 "worse than predicting the training median under grouped CV: not a usable date axis"})
    w_sig, _, _ = fit_full(mats["siglip2"][have], y, groups)
    directions["predicted_year(siglip2 ridge)"] = w_sig

    # independence
    names = [a["name"] for a in axes]
    corr = np.corrcoef(np.array([a["scores"] for a in axes]))
    dn = sorted(directions)
    dv = np.array([directions[n] / np.linalg.norm(directions[n]) for n in dn])
    independence = {
        "score_correlation": {"axes": names, "r": [[round(float(v), 3) for v in row] for row in corr]},
        "not_independent_pairs(|r|>0.6)": [[names[i], names[j], round(float(corr[i, j]), 3)]
                                           for i in range(len(names)) for j in range(i + 1, len(names))
                                           if abs(corr[i, j]) > 0.6],
        "direction_cosine(siglip2 space)": {"axes": dn, "cos": [[round(float(v), 3) for v in row] for row in dv @ dv.T]},
    }
    doc = {"schema": 1, "ids": ids, "axes": axes, "encoder_agreement": agreement, "date_cv": date_cv,
           "independence": independence,
           "encoders": {n: {"model_id": c.model_id, "revision": c.revision} for n, c in sorted(cfgs.items())}}
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    summary = {k: v for k, v in doc.items() if k not in ("ids", "axes")}
    summary["axes"] = [{k: a[k] for k in ("name", "top", "bottom") if k in a} for a in axes]
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
