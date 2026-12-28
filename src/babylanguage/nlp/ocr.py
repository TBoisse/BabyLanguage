"""Getting text out of images: photos, scans, screenshots (RapidOCR = PaddleOCR models on
onnxruntime, `ocr` extra). Synchronous, long-running functions."""

from collections.abc import Sequence
from functools import cache
from pathlib import Path

from babylanguage.config import get_settings
from babylanguage.nlp.layout import join_cut_words, page_text, straighten
from babylanguage.nlp.media import MediaError
from babylanguage.nlp.pipeline import zipf

# Alphabets the multilingual PP-OCRv6 model does not read (it covers Latin and Japanese).
_OWN_MODEL = {"ru": "eslav", "el": "el"}


class UnreadableImage(MediaError):
    pass


@cache
def _engine(model: str | None):
    try:
        from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR
    except ImportError as exc:
        raise MediaError("Lecture d'images indisponible (installer l'extra `ocr`)") from exc
    directory = Path(get_settings().ocr_model_dir).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    params = {"Global.model_root_dir": str(directory), "Global.log_level": "warning"}
    if model:
        params |= {
            "Rec.lang_type": LangRec(model),
            "Rec.ocr_version": OCRVersion.PPOCRV5,
            "Rec.model_type": ModelType.MOBILE,
        }
    return RapidOCR(params=params)


def _pixels(path: Path):
    """BGR array, turned the way the photo was taken."""
    import numpy as np
    from PIL import Image, ImageOps

    try:
        with Image.open(path) as image:
            return np.asarray(ImageOps.exif_transpose(image).convert("RGB"))[:, :, ::-1]
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise UnreadableImage from exc


def image_text(path: Path, code: str) -> str:
    engine = _engine(_OWN_MODEL.get(code))
    result = engine(_pixels(path))
    if result.txts is None:
        return ""
    corners = ([(float(x), float(y)) for x, y in box] for box in result.boxes)
    return page_text(straighten(zip(result.txts, corners, strict=True)), code)


def images_text(paths: Sequence[Path], code: str) -> str:
    """Text of the images one after the other. A single line break between two images: a
    sentence may go on from one page to the next (see `detection.join_sentence_lines`)."""
    texts = []
    for number, path in enumerate(paths, 1):
        try:
            texts.append(image_text(path, code))
        except UnreadableImage as exc:
            raise MediaError(f"Image {number} illisible (formats : JPEG, PNG, WebP)") from exc
    text = "\n".join(t for t in texts if t)
    return text if code == "ja" else join_cut_words(text, lambda word: zipf(word, code) > 0)
