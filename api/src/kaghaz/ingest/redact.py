"""Make a copy of a judgment PDF that is safe to publish.

The words are removed from the text layer and their pixels from the scan, not just covered, so
nothing hidden can be copied out of the file. Pages that are not the court's own words (covering
letters, the petition, address lists) are replaced by an empty page, which keeps page numbers equal
to those of the original.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from kaghaz.ingest.ocr import ocr_page
from kaghaz.ingest.parse import extract_lines, merge_ocr_lines, scanned_regions
from kaghaz.ingest.types import BBox, TextLine
from kaghaz.privacy.judgments import Span, spans_to_hide

LEFT_OUT = "This page of the published file is not part of the judgment and was left out."
_PAD_PT = 2.0
_PAD_CHARS = 1.5  # OCR gives a box per line, so a word's place in it is an estimate


@dataclass(frozen=True, slots=True)
class HiddenArea:
    """A place to hide that no rule can recognise, given by hand."""

    page: int
    bbox: BBox


@dataclass(frozen=True, slots=True)
class CleanOptions:
    """How to read the pages before cleaning them."""

    ocr_dpi: int
    ocr_languages: str
    ocr_min_chars: int


@dataclass(frozen=True, slots=True)
class CleanReport:
    """What was removed. It holds counts only, never the text."""

    pages_left_out: int
    areas_hidden: int


def clean_copy(
    source: Path,
    target: Path,
    *,
    keep: Sequence[int],
    areas: Sequence[HiddenArea],
    options: CleanOptions,
) -> CleanReport:
    """Write a cleaned copy of ``source`` to ``target``.

    Args:
        source: The published PDF.
        target: Where to write the copy.
        keep: Page numbers (from 1) that are the judgment itself.
        areas: Extra places to hide.
        options: OCR settings.
    """
    kept, hidden, left_out = set(keep), 0, 0
    with pymupdf.open(source, filetype="pdf") as pdf, pymupdf.open() as out:
        for index, page in enumerate(pdf):
            number = index + 1
            if number not in kept:
                left_out += 1
                blank = out.new_page(width=page.rect.width, height=page.rect.height)
                blank.insert_textbox((60, 120, page.rect.width - 60, 300), LEFT_OUT, fontsize=11)
                continue
            boxes = [
                *_boxes_to_hide(_read(page, options)),
                *(area.bbox for area in areas if area.page == number),
            ]
            _hide(page, boxes)
            hidden += len(boxes)
            out.insert_pdf(pdf, from_page=index, to_page=index, links=False, annots=False)
        # No metadata, scripts or attachments of the original survive the page copy.
        # Without a new file id every run writes the same bytes, so a re-run finds the document.
        out.save(target, garbage=4, deflate=True, no_new_id=True)
    return CleanReport(pages_left_out=left_out, areas_hidden=hidden)


def _read(page: pymupdf.Page, options: CleanOptions) -> list[TextLine]:
    lines = extract_lines(page)
    regions = scanned_regions(page, lines, min_chars=options.ocr_min_chars)
    if not regions:
        return lines
    found = ocr_page(page, dpi=options.ocr_dpi, languages=options.ocr_languages)
    return merge_ocr_lines(lines, found, regions)


def _boxes_to_hide(lines: Sequence[TextLine]) -> list[BBox]:
    spans = spans_to_hide([line.text for line in lines])
    return [_box(line, span) for line, found in zip(lines, spans, strict=True) for span in found]


def _box(line: TextLine, span: Span) -> BBox:
    """The part of the line's box that holds the characters, with some room to spare."""
    x0, y0, x1, y1 = line.bbox
    per_char = (x1 - x0) / max(len(line.text), 1)
    start, end = span[0] - _PAD_CHARS, span[1] + _PAD_CHARS
    return (
        max(x0, x0 + start * per_char) - _PAD_PT,
        y0 - _PAD_PT,
        min(x1, x0 + end * per_char) + _PAD_PT,
        y1 + _PAD_PT,
    )


def _hide(page: pymupdf.Page, boxes: Sequence[BBox]) -> None:
    if not boxes:
        return
    # Boxes are in the rotated page's coordinates; redactions are placed before rotation.
    for box in boxes:
        area = pymupdf.Rect(*box) * page.derotation_matrix
        page.add_redact_annot(area, fill=(0, 0, 0))
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
