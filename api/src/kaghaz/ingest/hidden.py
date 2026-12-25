"""Find text in a PDF that a person looking at the page cannot see."""

import pymupdf

from kaghaz.security.injection import ScanLine

_DPI = 72
_TINY = 3.0  # points; the smallest readable print is about 5
_MIN_LETTERS = 8  # shorter pieces are stray characters of the program that made the PDF
_MIN_CONTRAST = 24  # of 255, between the darkest and lightest point behind the text
_FLAGS = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_MEDIABOX_CLIP & ~pymupdf.TEXT_PRESERVE_IMAGES
# Without this, text outside the page is left out, which is what we are looking for.
_EVERYWHERE = pymupdf.INFINITE_RECT()


def hidden_lines(page: pymupdf.Page, page_no: int) -> list[ScanLine]:
    """Text that is off the page, too small to read, or the same colour as its background.

    Colour is judged on the drawn page, so white print on a dark table header is fine, and so is
    the invisible text layer that scanners put behind the picture of a page.

    Args:
        page: The page.
        page_no: Its number, from 1.

    Returns:
        The hidden pieces with the reason; empty for an ordinary page.
    """
    found: list[ScanLine] = []
    picture: pymupdf.Pixmap | None = None
    for block in page.get_text("dict", flags=_FLAGS, clip=_EVERYWHERE).get("blocks", []):
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                text = str(span.get("text", ""))
                if sum(c.isalnum() for c in text) < _MIN_LETTERS:
                    continue
                box = pymupdf.Rect(span["bbox"])
                if not box.intersects(page.rect):
                    found.append(ScanLine(page_no, text, "off_page"))
                    continue
                if float(span.get("size", _TINY)) < _TINY:
                    found.append(ScanLine(page_no, text, "tiny"))
                    continue
                if picture is None:
                    picture = page.get_pixmap(dpi=_DPI, colorspace=pymupdf.csGRAY)
                if _contrast(picture, box & page.rect, page.rect) < _MIN_CONTRAST:
                    found.append(ScanLine(page_no, text, "no_contrast"))
    return found


def _contrast(picture: pymupdf.Pixmap, box: pymupdf.Rect, page: pymupdf.Rect) -> int:
    """Difference between the lightest and darkest point inside a box."""
    scale = _DPI / 72
    left = max(0, int((box.x0 - page.x0) * scale))
    right = min(picture.width, int((box.x1 - page.x0) * scale) + 1)
    top = max(0, int((box.y0 - page.y0) * scale))
    bottom = min(picture.height, int((box.y1 - page.y0) * scale) + 1)
    if right <= left or bottom <= top:
        return 255
    samples = memoryview(picture.samples)
    rows = [
        samples[y * picture.stride + left : y * picture.stride + right] for y in range(top, bottom)
    ]
    return max(map(max, rows)) - min(map(min, rows))
