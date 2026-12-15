"""Build the offline What the Model Forgets study from the three inspected runs."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from generative_art.archive.manifest import read_manifest, resolve_local, usable

# Directory names and archive ids come from the run ledger and the manifest, respectively.
WORKS = (
    ("colombe_1152x768_all", "open-apollinaire-la-colombe-poignardee", "Dove",
     "Choose one word in the fountain. How many copies can it survive?"),
    ("hrabanus_1152x768_all", "open-hrabanus-laudibus-crucis-f24v", "Cross",
     "Find the green cross in the grid. Which arm disappears first?"),
    ("octobre_1152x768_all", "open-limbourg-tres-riches-heures-octobre", "October",
     "Look for the gold marks in the blue arch. Do they outlast the castle?"),
)
SIZE = (768, 1152)
PASSES = 30


def _reference(path: Path) -> Image.Image:
    """Recreate the white margins from the actual source for a pixel comparison at zero."""
    with Image.open(path) as src:
        ratio = min(SIZE[0] / src.width, SIZE[1] / src.height)
        fitted = src.convert("RGB").resize((round(src.width * ratio), round(src.height * ratio)),
                                           Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", SIZE, "white")
    canvas.paste(fitted, ((SIZE[0] - fitted.width) // 2, (SIZE[1] - fitted.height) // 2))
    return canvas


def _copy_run(folder: Path, dest: Path, record: dict, original: Path) -> None:
    run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    if not isinstance(run, dict) or not isinstance(run.get("input"), dict):
        raise ValueError(f"{folder}: missing run input")
    if run["input"].get("sha256") != record["sha256"]:
        raise ValueError(f"{folder}: input hash differs from {record['id']}")
    if run.get("passes") != PASSES or run.get("saved_passes") != list(range(PASSES + 1)):
        raise ValueError(f"{folder}: need the input and every copy from 1 to {PASSES}")
    if (not isinstance(run.get("model"), dict) or run["model"].get("repo") != "Lightricks/LTX-Video"
            or not str(run.get("component_run")).startswith("VAE only")):
        raise ValueError(f"{folder}: expected the LTX-Video autoencoder")
    dest.mkdir()
    for number in range(PASSES + 1):
        path = folder / f"pass_{number:04d}.png"
        with Image.open(path) as img:
            img.load()
            if img.format != "PNG" or img.size != SIZE or img.mode != "RGB":
                raise ValueError(f"{path}: expected an RGB PNG at {SIZE}")
            if number == 0 and img.tobytes() != _reference(original).tobytes():
                raise ValueError(f"{folder}: pass zero differs from the fitted archival source")
        shutil.copyfile(path, dest / path.name)


def build_copies(root: Path, runs: Path, out: Path) -> None:
    """Write a fresh site. Keep local job paths, raw run logs and original files out of it."""
    if out.exists() or out.is_symlink():
        raise ValueError(f"{out}: choose a new output directory")
    records, report = read_manifest(root / "data/MANIFEST.jsonl", root)
    ready = {r["id"]: r for r in usable(records, report)}
    cards = []
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / "site"
        stage.mkdir()
        for name, rid, title, prompt in WORKS:
            if rid not in ready:
                raise ValueError(f"{rid}: missing, unverified or not ready to process")
            record = ready[rid]
            card = {"name": name, "label": title, "prompt": prompt}
            for field in ("id", "title", "record_url", "creator", "required_credit", "rights_label"):
                value = record[field]
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"{rid}: missing {field}")
                card[field] = value
            if not card["record_url"].startswith("https://"):
                raise ValueError(f"{rid}: expected an HTTPS source link")
            _copy_run(runs / name, stage / name, record, resolve_local(record, root))
            cards.append(card)
        template = Path(__file__).with_name("copies.html").read_text(encoding="utf-8")
        data = json.dumps(cards, ensure_ascii=False).replace("<", "\\u003c")
        (stage / "index.html").write_text(template.replace("__WORKS__", data), encoding="utf-8")
        stage.rename(out)
