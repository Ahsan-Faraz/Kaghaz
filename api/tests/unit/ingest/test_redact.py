"""The cleaned copy of a judgment holds nothing that was hidden."""

from pathlib import Path

import pymupdf
import pytest

from kaghaz.ingest.redact import LEFT_OUT, CleanOptions, HiddenArea, clean_copy

pytestmark = pytest.mark.unit
OPTIONS = CleanOptions(ocr_dpi=100, ocr_languages="eng", ocr_min_chars=5)
LINES = [
    ["Covering letter of an office"],
    [
        "IN THE SAMPLE HIGH COURT",
        "Sample Person r/o House No. 0 Sample Street",
        "CNIC 00000-0000000-0",
        "The petition is allowed.",
        "Respondent of 00-K, Sample Block",
    ],
]


@pytest.fixture
def source(tmp_path: Path) -> Path:
    path = tmp_path / "source.pdf"
    with pymupdf.open() as pdf:
        for lines in LINES:
            page = pdf.new_page()
            for n, line in enumerate(lines):
                page.insert_text((72, 100 + 30 * n), line)
        pdf.set_metadata({"author": "Sample Person"})
        pdf.save(path)
    return path


def clean(source: Path, name: str = "clean.pdf") -> Path:
    target = source.with_name(name)
    area = HiddenArea(page=2, bbox=(72, 205, 400, 226))
    clean_copy(source, target, keep=[2], areas=[area], options=OPTIONS)
    return target


def test_hidden_words_are_gone_from_the_file(source: Path) -> None:
    with pymupdf.open(clean(source)) as pdf:
        text = pdf[1].get_text()
        author = (pdf.metadata or {}).get("author")

    assert "The petition is allowed." in text
    assert "Sample Person" in text
    for secret in ("Street", "00000", "Block"):
        assert secret not in text
    assert not author


def test_pages_that_are_not_the_judgment_are_emptied(source: Path) -> None:
    with pymupdf.open(clean(source)) as pdf:
        assert pdf.page_count == 2
        assert "Covering" not in pdf[0].get_text()
        assert LEFT_OUT[:40] in " ".join(pdf[0].get_text().split())


def test_pixels_of_a_scan_are_blacked_out(source: Path, tmp_path: Path) -> None:
    scan = tmp_path / "scan.pdf"
    with pymupdf.open(source) as pdf, pymupdf.open() as out:
        page = out.new_page()
        page.insert_image(page.rect, pixmap=pdf[1].get_pixmap(dpi=100))
        out.save(scan)
    target = tmp_path / "scan-clean.pdf"
    area = HiddenArea(page=1, bbox=(72, 115, 400, 175))
    options = CleanOptions(ocr_dpi=100, ocr_languages="eng", ocr_min_chars=0)  # no OCR here

    clean_copy(scan, target, keep=[1], areas=[area], options=options)

    with pymupdf.open(target) as pdf:
        image = pymupdf.Pixmap(pdf, pdf[0].get_images()[0][0])
        x, y = int(200 * image.width / 595), int(130 * image.height / 842)
        row = {image.pixel(i, y) for i in range(x, x + 60)}
    assert len(row) == 1  # one flat colour: no letters left in the picture itself


def test_cleaning_twice_gives_the_same_file(source: Path) -> None:
    assert clean(source, "a.pdf").read_bytes() == clean(source, "b.pdf").read_bytes()
