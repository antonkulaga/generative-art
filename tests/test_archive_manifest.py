import json

import numpy as np
import pytest
from PIL import Image

from generative_art.archive.manifest import (
    FIELDS,
    READY,
    ManifestError,
    file_facts,
    parse_lines,
    read_manifest,
    usable,
    write_manifest,
)


def make_images(root, n, size=(40, 30)):
    rng = np.random.default_rng(0)
    recs = []
    for i in range(n):
        p = root / "data" / "media" / f"img{i}.png"
        p.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(rng.integers(0, 255, (size[1], size[0], 3), dtype=np.uint8)).save(p)
        rec = {k: None for k in FIELDS}
        rec.update(id=f"r{i:02d}", permission_status=READY, local_path=str(p.relative_to(root)), **file_facts(p))
        recs.append(rec)
    return recs


def test_round_trip(tmp_path):
    recs = make_images(tmp_path, 3)
    m = tmp_path / "M.jsonl"
    write_manifest(list(reversed(recs)), m)
    back, report = read_manifest(m, tmp_path)
    assert report.ok
    assert back == sorted(recs, key=lambda r: r["id"])


def test_file_facts_size(tmp_path):
    recs = make_images(tmp_path, 1, size=(37, 21))
    assert (recs[0]["width"], recs[0]["height"]) == (37, 21)


def test_sha_mismatch_and_missing_are_reported_not_dropped(tmp_path):
    recs = make_images(tmp_path, 3)
    recs[0]["sha256"] = "0" * 64
    (tmp_path / recs[1]["local_path"]).unlink()
    m = tmp_path / "M.jsonl"
    write_manifest(recs, m)
    back, report = read_manifest(m, tmp_path)
    assert {r["id"] for r in back} == {r["id"] for r in recs}
    assert report.problems["sha256 mismatch"] == ["r00"]
    assert report.problems["file missing"] == ["r01"]
    assert [r["id"] for r in usable(back, report)] == ["r02"]
    assert "sha256 mismatch: 1" in report.summary()


def test_null_sha_is_unknown_not_ok(tmp_path):
    recs = make_images(tmp_path, 1)
    recs[0]["sha256"] = None
    m = tmp_path / "M.jsonl"
    write_manifest(recs, m)
    _, report = read_manifest(m, tmp_path)
    assert report.problems["sha256 unknown (null)"] == ["r00"]


def test_empty_manifest(tmp_path):
    m = tmp_path / "M.jsonl"
    m.write_text("")
    back, report = read_manifest(m, tmp_path)
    assert back == [] and report.ok


def test_malformed_missing_field_duplicate(tmp_path):
    good = {k: None for k in FIELDS} | {"id": "a", "local_path": "x.png"}
    lacking = {k: v for k, v in good.items() if k != "rights_label"} | {"id": "b"}
    text = "\n".join([json.dumps(good), "{not json", json.dumps(lacking), json.dumps(good)])
    recs, report = parse_lines(text)
    assert [r["id"] for r in recs] == ["a"]
    assert set(report.problems) == {"malformed JSON", "missing field", "duplicate id"}
    m = tmp_path / "M.jsonl"
    m.write_text(text)
    with pytest.raises(ManifestError):
        read_manifest(m, tmp_path)


def test_reference_only_row_with_null_path_is_valid_and_excluded(tmp_path):
    recs = make_images(tmp_path, 2)
    ref = {k: None for k in FIELDS} | {"id": "ref", "permission_status": "reference-only: permission required"}
    m = tmp_path / "M.jsonl"
    write_manifest(recs + [ref], m)
    back, report = read_manifest(m, tmp_path)
    assert report.ok
    assert {r["id"] for r in back} == {"r00", "r01", "ref"}
    assert [r["id"] for r in usable(back, report)] == ["r00", "r01"]
    assert report.excluded == {"permission_status 'reference-only: permission required'": ["ref"]}


def test_real_file_but_not_ready_is_excluded(tmp_path):
    recs = make_images(tmp_path, 3)
    recs[1]["permission_status"] = "reference-only: permission required"
    recs[2]["permission_status"] = None
    m = tmp_path / "M.jsonl"
    write_manifest(recs, m)
    back, report = read_manifest(m, tmp_path)
    assert report.ok
    assert [r["id"] for r in usable(back, report)] == ["r00"]
    assert sum(len(v) for v in report.excluded.values()) == 2
    assert report.excluded["permission_status None"] == ["r02"]


def test_ready_with_null_sha_is_excluded(tmp_path):
    recs = make_images(tmp_path, 2)
    recs[0]["sha256"] = None
    m = tmp_path / "M.jsonl"
    write_manifest(recs, m)
    back, report = read_manifest(m, tmp_path)
    assert [r["id"] for r in usable(back, report)] == ["r01"]
    assert report.excluded == {"sha256 unknown (null)": ["r00"]}
    assert "excluded from processing: 1" in report.exclusion_summary()


def test_usable_is_exactly_ready_present_matching(tmp_path):
    recs = make_images(tmp_path, 4)
    recs[0]["sha256"] = "1" * 64
    (tmp_path / recs[1]["local_path"]).unlink()
    recs[2]["permission_status"] = "ready-to-process "  # not exactly the status
    m = tmp_path / "M.jsonl"
    write_manifest(recs, m)
    back, report = read_manifest(m, tmp_path)
    kept = usable(back, report)
    assert [r["id"] for r in kept] == ["r03"]
    excluded = {i for v in report.excluded.values() for i in v}
    assert excluded | {r["id"] for r in kept} == {r["id"] for r in recs}
    assert excluded.isdisjoint(r["id"] for r in kept)
