"""Offline pass viewer. Set GENART_VAE_RUNS to the directory containing the three original runs."""

import io
import json
import os
from pathlib import Path

import pytest
from PIL import Image, ImageChops

from generative_art.demo.copies import PASSES, WORKS, build_copies


def test_missing_records_and_existing_output_are_refused(tmp_path):
    root = tmp_path / "checkout"
    (root / "data").mkdir(parents=True)
    (root / "data/MANIFEST.jsonl").write_text("")
    out = tmp_path / "study"
    with pytest.raises(ValueError, match="missing, unverified or not ready"):
        build_copies(root, tmp_path, out)
    assert not out.exists()
    out.mkdir()
    with pytest.raises(ValueError, match="new output"):
        build_copies(root, tmp_path, out)
    assert out.is_dir()


@pytest.fixture
def runs():
    if "GENART_VAE_RUNS" not in os.environ:
        pytest.skip("set GENART_VAE_RUNS for tests with the private VAE runs")
    return Path(os.environ["GENART_VAE_RUNS"])


def test_refuse_wrong_source_or_missing_pass(tmp_path, runs):
    folder = runs / WORKS[0][0]
    source = tmp_path / folder.name
    source.mkdir()
    run = json.loads((folder / "run.json").read_text())
    other = json.loads((runs / WORKS[1][0] / "run.json").read_text())
    out = tmp_path / "study"
    record = source / "run.json"
    record.write_text(json.dumps(other))
    with pytest.raises(ValueError, match="input hash"):
        build_copies(Path.cwd(), tmp_path, out)
    assert not out.exists()
    record.write_text(json.dumps(run))
    first = source / "pass_0000.png"
    first.symlink_to((folder / "pass_0001.png").resolve())
    with pytest.raises(ValueError, match="pass zero differs"):
        build_copies(Path.cwd(), tmp_path, out)
    assert not out.exists()
    first.unlink()
    first.symlink_to((folder / first.name).resolve())
    with pytest.raises(FileNotFoundError, match="pass_0001"):
        build_copies(Path.cwd(), tmp_path, out)
    assert not out.exists()


def test_browser_reveals_exact_source_pixels_and_restores_copy(tmp_path, runs):
    sync_api = pytest.importorskip("playwright.sync_api")
    out = tmp_path / "study"
    build_copies(Path.cwd(), runs, out)
    with sync_api.sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(5000)
        page.goto((out / "index.html").as_uri())
        sheet = page.locator("#sheet")
        slider = page.locator("#pass")

        def shot():
            page.wait_for_selector('#sheet[aria-busy="false"]')
            assert not page.locator("#failure").text_content()
            return Image.open(io.BytesIO(sheet.screenshot())).convert("RGB")

        for folder, _, name, _ in WORKS:
            page.get_by_role("button", name=name).click()
            original = shot()
            assert page.locator("#evidence").text_content() == "Archival source"
            slider.fill(str(PASSES))
            copy = shot()
            assert page.locator("#evidence").text_content() == "Model output"
            assert page.locator("#frame").get_attribute("src") == f"{folder}/pass_{PASSES:04d}.png"
            box = sheet.bounding_box()
            page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            page.mouse.down()
            revealed = shot()
            page.mouse.up()
            x, y = revealed.width // 2, revealed.height // 2
            center = (x - 45, y - 45, x + 45, y + 45)
            assert ImageChops.difference(copy, original).crop(center).getbbox()
            assert not ImageChops.difference(revealed, original).crop(center).getbbox()
            assert not ImageChops.difference(revealed, copy).crop((0, 0, x, y // 2)).getbbox()
            assert shot().tobytes() == copy.tobytes()
            sheet.focus()
            page.keyboard.down("Space")
            assert page.locator("#ring").is_visible()
            page.keyboard.up("Space")
            assert not page.locator("#ring").is_visible()
        # A missing image must never show the previous page under a new counter.
        (out / folder / "pass_0005.png").unlink()
        slider.fill("5")
        page.wait_for_selector('#sheet[aria-busy="false"]', state="attached")
        assert "copy 5" in page.locator("#failure").text_content()
        assert not sheet.is_visible()
        slider.fill("1")
        shot()
        browser.close()
