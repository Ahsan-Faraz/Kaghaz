"""OCR for scanned pages only (Tesseract via pytesseract), mapped back to PDF-point coordinates."""

from collections import defaultdict
from typing import Any

import pymupdf
import pytesseract
from PIL import Image

from kaghaz.core.enums import TextSource
from kaghaz.ingest.types import TextLine

_MAX_PIXELS = 60_000_000  # render cap: bounds memory for huge or hostile page sizes
_OCR_TIMEOUT_S = 180


class OcrUnavailableError(RuntimeError):
    """Tesseract (or its language data) is not installed in this environment."""


def ocr_page(page: pymupdf.Page, *, dpi: int, languages: str) -> list[TextLine]:
    """Render the page to greyscale and OCR it; returns lines with top-left PDF-point bboxes."""
    dpi = _safe_dpi(page, dpi)
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
    image = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    try:
        data = pytesseract.image_to_data(
            image,
            lang=languages,
            config="--psm 3",
            output_type=pytesseract.Output.DICT,
            timeout=_OCR_TIMEOUT_S,
        )
    except (pytesseract.TesseractNotFoundError, pytesseract.TesseractError) as exc:
        raise OcrUnavailableError(str(exc)) from exc
    return group_words(data, scale=72.0 / dpi)


def _safe_dpi(page: pymupdf.Page, dpi: int) -> int:
    pixels = page.rect.width * page.rect.height * (dpi / 72.0) ** 2
    if pixels <= _MAX_PIXELS:
        return dpi
    return max(72, int(dpi * (_MAX_PIXELS / pixels) ** 0.5))


def group_words(data: dict[str, list[Any]], *, scale: float) -> list[TextLine]:
    """Group Tesseract word boxes into lines (block, paragraph, line) and scale pixels -> points.

    Args:
        data: ``pytesseract.image_to_data`` output as a dict of parallel lists.
        scale: points per pixel (``72 / dpi``).
    """
    words: dict[tuple[int, int, int], list[int]] = defaultdict(list)
    for i, text in enumerate(data["text"]):
        if str(text).strip() and float(data["conf"][i]) >= 0:
            words[
                (int(data["block_num"][i]), int(data["par_num"][i]), int(data["line_num"][i]))
            ].append(i)

    lines: list[TextLine] = []
    for key in sorted(words):
        idx = words[key]
        x0 = min(int(data["left"][i]) for i in idx)
        y0 = min(int(data["top"][i]) for i in idx)
        x1 = max(int(data["left"][i]) + int(data["width"][i]) for i in idx)
        y1 = max(int(data["top"][i]) + int(data["height"][i]) for i in idx)
        confs = [float(data["conf"][i]) for i in idx]
        lines.append(
            TextLine(
                text=" ".join(str(data["text"][i]).strip() for i in idx),
                bbox=(
                    round(x0 * scale, 2),
                    round(y0 * scale, 2),
                    round(x1 * scale, 2),
                    round(y1 * scale, 2),
                ),
                source=TextSource.OCR,
                confidence=round(sum(confs) / len(confs) / 100.0, 3),
            )
        )
    return lines
