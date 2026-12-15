"""Read and validate an image manifest (JSONL, one record per image).

Every record carries every field in `FIELDS`; an unknown value is an explicit JSON `null`, never a missing key and
never a default filled in here. Validation reports problems aggregated by reason with counts; it never drops a
record silently. A record whose file is missing or whose sha256 differs stays in the list and is named in the report.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

FIELDS: tuple[str, ...] = (
    "id",
    "title",
    "creator",
    "date_or_version",
    "archive",
    "record_url",
    "media_url",
    "local_path",
    "sha256",
    "rights_label",
    "rights_url",
    "permission_status",
    "required_credit",
    "width",
    "height",
    "parent_video_id",
    "timestamp_seconds",
    "notes",
)
# Fields that must hold a non-null value for a record to be usable at all.
NON_NULL: tuple[str, ...] = ("id", "local_path")


class ManifestError(ValueError):
    """The manifest cannot be used: malformed lines, duplicate ids or missing fields."""


@dataclass
class Report:
    """Problems found, by reason, each with the ids (or line numbers) it concerns."""

    problems: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))

    def add(self, reason: str, where: str) -> None:
        self.problems[reason].append(where)

    @property
    def ok(self) -> bool:
        return not self.problems

    def summary(self) -> str:
        if self.ok:
            return "manifest: no problems"
        lines = ["manifest problems:"]
        for reason in sorted(self.problems):
            items = self.problems[reason]
            shown = ", ".join(items[:5]) + (" ..." if len(items) > 5 else "")
            lines.append(f"  {reason}: {len(items)} ({shown})")
        return "\n".join(lines)


def file_facts(path: str | Path) -> dict:
    """sha256, width and height of an image file."""
    p = Path(path)
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    with Image.open(p) as im:
        w, hgt = im.size
    return {"sha256": h.hexdigest(), "width": w, "height": hgt}


def parse_lines(text: str) -> tuple[list[dict], Report]:
    """Parse JSONL text. Structural errors (bad JSON, missing fields, duplicate ids) go into the report."""
    report = Report()
    records: list[dict] = []
    seen: set[str] = set()
    for n, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError as e:
            report.add("malformed JSON", f"line {n}: {e.msg}")
            continue
        if not isinstance(rec, dict):
            report.add("malformed JSON", f"line {n}: not an object")
            continue
        missing = [k for k in FIELDS if k not in rec]
        if missing:
            report.add("missing field", f"line {n}: {','.join(missing)}")
            continue
        nulls = [k for k in NON_NULL if rec[k] is None]
        if nulls:
            report.add("required value null", f"line {n}: {','.join(nulls)}")
            continue
        if rec["id"] in seen:
            report.add("duplicate id", str(rec["id"]))
            continue
        seen.add(rec["id"])
        records.append(rec)
    return records, report


def check_files(records: list[dict], root: Path, report: Report, verify_sha: bool = True) -> None:
    """Check each record's file against its recorded sha256; problems go into the report, records stay."""
    for rec in records:
        p = resolve_local(rec, root)
        if not p.is_file():
            report.add("file missing", rec["id"])
            continue
        if verify_sha:
            if rec["sha256"] is None:
                report.add("sha256 unknown (null)", rec["id"])
                continue
            if file_facts(p)["sha256"] != rec["sha256"]:
                report.add("sha256 mismatch", rec["id"])


def resolve_local(rec: dict, root: Path) -> Path:
    p = Path(rec["local_path"])
    return p if p.is_absolute() else (root / p)


def read_manifest(path: str | Path, root: Path, *, strict: bool = True, verify_files: bool = True) -> tuple[list[dict], Report]:
    """Read a manifest. With `strict`, structural problems raise ManifestError (file problems never raise; they
    are reported). Records come back sorted by id."""
    text = Path(path).read_text(encoding="utf-8")
    records, report = parse_lines(text)
    if strict and not report.ok:
        raise ManifestError(report.summary())
    if verify_files:
        check_files(records, root, report)
    records.sort(key=lambda r: r["id"])
    return records, report


def usable(records: list[dict], report: Report) -> list[dict]:
    """Records whose file is present and matches; the caller must have printed the report."""
    bad = set()
    for reason in ("file missing", "sha256 mismatch"):
        bad.update(report.problems.get(reason, []))
    return [r for r in records if r["id"] not in bad]


def write_manifest(records: list[dict], path: str | Path) -> None:
    """Write records sorted by id, keys in FIELDS order."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8") as f:
        for rec in sorted(records, key=lambda r: r["id"]):
            f.write(json.dumps({k: rec[k] for k in FIELDS}, ensure_ascii=False) + "\n")
