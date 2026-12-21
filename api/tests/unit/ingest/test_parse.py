import pymupdf
import pytest

from kaghaz.core.enums import TextSource
from kaghaz.ingest.parse import extract_lines, merge_ocr_lines, needs_ocr, scanned_regions
from kaghaz.ingest.types import TextLine

pytestmark = pytest.mark.unit


def test_lines_have_text_bboxes_and_bold_heading(digital_pdf: bytes) -> None:
    with pymupdf.open(stream=digital_pdf, filetype="pdf") as doc:
        page = doc[0]
        lines = extract_lines(page)
        width, height = page.rect.width, page.rect.height

    heading, first = lines[0], lines[1]
    assert heading.text == "Synthetic Tax Ordinance - Part 1"
    assert heading.is_bold
    assert first.text == "Section 114. Return of income."
    assert first.source is TextSource.PDF
    for line in lines:
        x0, y0, x1, y1 = line.bbox
        assert 0 <= x0 < x1 <= width
        assert 0 <= y0 < y1 <= height
    assert [line.bbox[1] for line in lines] == sorted(line.bbox[1] for line in lines)


def test_digital_page_does_not_need_ocr(digital_pdf: bytes) -> None:
    with pymupdf.open(stream=digital_pdf, filetype="pdf") as doc:
        assert not needs_ocr(doc[0], extract_lines(doc[0]), min_chars=25)


def test_image_only_page_needs_ocr(scanned_pdf: bytes) -> None:
    with pymupdf.open(stream=scanned_pdf, filetype="pdf") as doc:
        lines = extract_lines(doc[0])

        assert lines == []
        assert needs_ocr(doc[0], lines, min_chars=25)


def test_blank_page_without_images_is_not_sent_to_ocr() -> None:
    with pymupdf.open() as doc:
        page = doc.new_page()
        assert not needs_ocr(page, [], min_chars=25)


def _header_over_scan_page(doc: pymupdf.Document) -> pymupdf.Page:
    """Gazette style: typed header line, scanned body image (no text layer)."""
    body = pymupdf.open()
    body_page = body.new_page(width=360, height=400)
    body_page.insert_text((20, 40), "Section 83C. Cargo tracking.", fontsize=14)
    pix = body_page.get_pixmap(dpi=100)
    page = doc.new_page()
    page.insert_text((72, 60), "PART I] THE GAZETTE OF PAKISTAN, EXTRA. 227", fontsize=11)
    page.insert_image(pymupdf.Rect(120, 100, 480, 500), stream=pix.tobytes("png"))
    body.close()
    return page


def test_typed_header_over_scanned_body_still_needs_ocr() -> None:
    with pymupdf.open() as doc:
        page = _header_over_scan_page(doc)
        lines = extract_lines(page)

        assert sum(len(ln.text) for ln in lines) > 25  # page-level text alone looks digital
        (region,) = scanned_regions(page, lines, min_chars=25)
        assert region == pytest.approx((120, 100, 480, 500), abs=1)  # aspect ratio kept


def test_small_logo_image_does_not_trigger_ocr() -> None:
    with pymupdf.open() as doc:
        logo = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), False)
        page = doc.new_page()
        page.insert_image(pymupdf.Rect(20, 20, 80, 80), pixmap=logo)

        assert not needs_ocr(page, [], min_chars=25)


def test_scan_with_its_own_text_layer_is_not_reocrd(digital_pdf: bytes) -> None:
    with pymupdf.open(stream=digital_pdf, filetype="pdf") as doc:
        page = doc[0]
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 50, 50), False)
        page.insert_image(page.rect, pixmap=pix, overlay=False)  # image behind real text

        assert not needs_ocr(page, extract_lines(page), min_chars=25)


def _line(text: str, bbox: tuple[float, float, float, float], source: TextSource) -> TextLine:
    return TextLine(text=text, bbox=bbox, source=source)


def test_merge_keeps_pdf_text_and_adds_ocr_only_inside_scanned_regions() -> None:
    header = _line("GAZETTE 227", (72, 50, 300, 62), TextSource.PDF)
    ocr_dup = _line("GAZETTE 227", (73, 51, 299, 61), TextSource.OCR)
    ocr_body = _line("Section 83C.", (130, 120, 300, 134), TextSource.OCR)
    ocr_outside = _line("noise", (500, 700, 540, 710), TextSource.OCR)

    merged = merge_ocr_lines(
        [header], [ocr_body, ocr_outside, ocr_dup], [(120.0, 100.0, 480.0, 500.0)]
    )

    assert merged == [header, ocr_body]


def test_text_running_past_the_page_edge_is_clamped_to_the_page() -> None:
    with pymupdf.open() as doc:
        page = doc.new_page(width=200, height=200)
        page.insert_text((150, 100), "overflowing words here", fontsize=12)
        (line,) = extract_lines(page)

    assert line.bbox[2] == 200
    assert line.bbox[0] < line.bbox[2]
