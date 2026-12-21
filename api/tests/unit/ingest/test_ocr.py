import shutil

import pymupdf
import pytest

from kaghaz.core.enums import TextSource
from kaghaz.ingest.ocr import group_words, ocr_page

pytestmark = pytest.mark.unit


def _tess(words: list[tuple[str, int, int, int, int, int, float]]) -> dict[str, list[object]]:
    keys = ["text", "block_num", "par_num", "line_num", "left", "top", "conf"]
    data: dict[str, list[object]] = {k: [] for k in [*keys, "width", "height"]}
    for text, block, par, line, left, top, conf in words:
        for k, v in zip(keys, (text, block, par, line, left, top, conf), strict=True):
            data[k].append(v)
        data["width"].append(50)
        data["height"].append(20)
    return data


def test_words_group_into_lines_and_scale_to_points() -> None:
    data = _tess(
        [
            ("Section", 1, 1, 1, 100, 100, 96.0),
            ("114", 1, 1, 1, 160, 102, 90.0),
            ("", 1, 1, 1, 0, 0, -1),  # tesseract structural row
            ("Return", 1, 1, 2, 100, 140, 80.0),
        ]
    )

    lines = group_words(data, scale=72 / 300)

    assert [line.text for line in lines] == ["Section 114", "Return"]
    assert lines[0].bbox == (24.0, 24.0, 50.4, 29.28)
    assert lines[0].confidence == pytest.approx(0.93)
    assert all(line.source is TextSource.OCR for line in lines)


@pytest.mark.slow
@pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract not installed")
def test_real_ocr_reads_scanned_page(scanned_pdf: bytes) -> None:
    with pymupdf.open(stream=scanned_pdf, filetype="pdf") as doc:
        lines = ocr_page(doc[0], dpi=300, languages="eng")

    assert any("Section 114" in line.text for line in lines)
