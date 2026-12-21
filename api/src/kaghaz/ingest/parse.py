"""Text-layer extraction with PyMuPDF: lines with bounding boxes, font size and boldness."""

import pymupdf

from kaghaz.core.enums import TextSource
from kaghaz.ingest.types import BBox, TextLine

_BOLD_FLAG = 1 << 4  # PyMuPDF span flag bit for bold
# Images smaller than this share of the page (logos, stamps) are never treated as scans.
_MIN_SCAN_SHARE = 0.10


def extract_lines(page: pymupdf.Page) -> list[TextLine]:
    """Lines from the page's text layer in reading order. Empty lines are dropped."""
    data = page.get_text("dict", sort=True)
    lines: list[TextLine] = []
    for block in data.get("blocks", []):
        if block.get("type") != 0:  # 0 = text, 1 = image
            continue
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            text = "".join(span.get("text", "") for span in spans).strip()
            if not text:
                continue
            lines.append(
                TextLine(
                    text=text,
                    bbox=_clamp(line["bbox"], page.rect),
                    source=TextSource.PDF,
                    font_size=round(max(float(s.get("size", 0.0)) for s in spans), 2),
                    is_bold=any(int(s.get("flags", 0)) & _BOLD_FLAG for s in spans),
                )
            )
    return lines


def scanned_regions(page: pymupdf.Page, lines: list[TextLine], *, min_chars: int) -> list[BBox]:
    """Large drawn images that carry (almost) no real text: the parts of the page to OCR.

    Looking per image, not per page, matters: gazette scans often have a typed header
    over a scanned body, so the page has some text but the body has none.
    """
    page_area = abs(page.rect)
    regions: list[BBox] = []
    for info in page.get_image_info():
        rect = pymupdf.Rect(info["bbox"]) & page.rect
        if rect.is_empty or abs(rect) < _MIN_SCAN_SHARE * page_area:
            continue
        inside = sum(len(ln.text.replace(" ", "")) for ln in lines if _centre_in(ln.bbox, rect))
        if inside < min_chars:
            regions.append((rect.x0, rect.y0, rect.x1, rect.y1))
    return regions


def needs_ocr(page: pymupdf.Page, lines: list[TextLine], *, min_chars: int) -> bool:
    """True when some large image on the page has no text layer of its own."""
    return bool(scanned_regions(page, lines, min_chars=min_chars))


def merge_ocr_lines(
    text_lines: list[TextLine], ocr_lines: list[TextLine], regions: list[BBox]
) -> list[TextLine]:
    """Keep the exact PDF text; add OCR lines only inside scanned regions, in reading order."""
    regions_rects = [pymupdf.Rect(r) for r in regions]
    text_rects = [pymupdf.Rect(ln.bbox) for ln in text_lines]
    added = [
        ln
        for ln in ocr_lines
        if any(_centre_in(ln.bbox, r) for r in regions_rects)
        and not any(_centre_in(ln.bbox, t) for t in text_rects)
    ]
    return sorted([*text_lines, *added], key=lambda ln: (round(ln.bbox[1]), ln.bbox[0]))


def _clamp(bbox: tuple[float, float, float, float], rect: pymupdf.Rect) -> BBox:
    """Clip a box to the page: some PDFs place text a few points past the edge."""
    x0, y0, x1, y1 = (float(v) for v in bbox)
    return (
        round(max(x0, rect.x0), 2),
        round(max(y0, rect.y0), 2),
        round(min(x1, rect.x1), 2),
        round(min(y1, rect.y1), 2),
    )


def _centre_in(bbox: BBox, rect: pymupdf.Rect) -> bool:
    return bool(rect.contains(pymupdf.Point((bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2)))
