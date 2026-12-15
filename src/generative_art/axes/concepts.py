"""Concept axes defined by two text prompts in SigLIP 2's joint space, with no training.

An image's score on the axis (t_plus, t_minus) is cos(img, t_plus) - cos(img, t_minus). Image vectors are the
cached, L2-normalised `get_image_features`; text vectors are `get_text_features` of the same checkpoint and
revision, L2-normalised, with the tokenizer padded to 64 tokens as the model was trained. Because every vector is
unit length, the score is img . (t_plus - t_minus): the axis direction in image space is t_plus - t_minus.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


@dataclass(frozen=True)
class TextAxis:
    name: str
    plus: str
    minus: str


DEFAULT_AXES = (
    TextAxis("handwriting_vs_photograph", "a handwritten manuscript page", "a photograph"),
    TextAxis("letters_as_picture_vs_plain_text",
             "letters and words arranged to form a picture", "a page of plain printed text"),
    TextAxis("sculpture_vs_painting", "a photograph of a sculpture", "a painting"),
    TextAxis("faded_old_vs_crisp_modern", "an old faded document", "a crisp modern print"),
)


class SiglipText:
    def __init__(self, model_id: str, revision: str, device: str = "cpu"):
        self.model_id, self.revision, self.device = model_id, revision, device
        self._model = self._proc = None

    def encode(self, prompts: list[str]) -> np.ndarray:
        import torch
        from transformers import AutoModel, AutoProcessor

        if self._model is None:
            self._model = AutoModel.from_pretrained(self.model_id, revision=self.revision).eval().to(self.device)
            self._proc = AutoProcessor.from_pretrained(self.model_id, revision=self.revision)
        inputs = self._proc(text=prompts, padding="max_length", max_length=64, truncation=True, return_tensors="pt")
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        with torch.inference_mode():
            out = self._model.get_text_features(**inputs)
        v = (out if isinstance(out, torch.Tensor) else out.pooler_output).float().cpu().numpy()
        return (v / np.linalg.norm(v, axis=1, keepdims=True)).astype(np.float32)


def axis_scores(img: np.ndarray, t_plus: np.ndarray, t_minus: np.ndarray) -> np.ndarray:
    """cos(img, t_plus) - cos(img, t_minus) per row; vectors are normalised here, so inputs need not be."""
    img = img / np.linalg.norm(img, axis=1, keepdims=True)
    tp, tm = t_plus / np.linalg.norm(t_plus), t_minus / np.linalg.norm(t_minus)
    return img @ tp - img @ tm


def strip(paths_top: list[Path], paths_bottom: list[Path], label: str, scores_top, scores_bottom,
          out: Path, cell: int = 200) -> Path:
    """Two rows (highest scores, lowest scores), each image padded into a square cell, never cropped."""
    n = max(len(paths_top), len(paths_bottom))
    head, row_lab = 46, 18
    W, H = n * cell, head + 2 * (cell + row_lab)
    sheet = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()
    d.text((6, 4), label, fill="black", font=font)
    for r, (paths, scores, title) in enumerate(((paths_top, scores_top, "highest (toward the first prompt)"),
                                               (paths_bottom, scores_bottom, "lowest (toward the second prompt)"))):
        y0 = head + r * (cell + row_lab)
        d.text((6, y0), title, fill="black", font=font)
        for i, (p, s) in enumerate(zip(paths, scores)):
            with Image.open(p) as im:
                im = im.convert("RGB")
                im.thumbnail((cell - 8, cell - 22))
                x = i * cell + (cell - im.width) // 2
                sheet.paste(im, (x, y0 + row_lab))
            d.text((i * cell + 4, y0 + row_lab + cell - 18), f"{s:+.3f}", fill="black", font=font)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return out
