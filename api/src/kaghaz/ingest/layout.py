"""Layout analysis with Docling: labelled regions (title, section_header, list_item, table...).

Docling pulls in torch and layout models, so it is imported lazily and the converter is built
once per process (worker). Its own OCR is disabled: scanned pages go through Tesseract (ocr.py).
"""

from collections import defaultdict
from pathlib import Path
from typing import Any, Protocol

from kaghaz.ingest.types import LayoutBlock

_MAX_BLOCK_TEXT = 500


class LayoutAnalyzer(Protocol):
    """Anything that returns layout blocks per 1-based page number."""

    def analyse(self, pdf_path: Path, *, pages: tuple[int, int]) -> dict[int, list[LayoutBlock]]:
        """Layout blocks keyed by page number, for pages ``first..last`` (1-based, inclusive)."""
        ...


class DoclingLayoutAnalyzer:
    """Docling-backed analyzer. Construct once per process; reuse across documents."""

    def __init__(self) -> None:
        """Build the Docling converter (loads layout models)."""
        from docling.datamodel.base_models import InputFormat  # noqa: PLC0415  # reason: heavy, lazy
        from docling.datamodel.pipeline_options import PdfPipelineOptions  # noqa: PLC0415
        from docling.document_converter import DocumentConverter, PdfFormatOption  # noqa: PLC0415

        options = PdfPipelineOptions(do_ocr=False, do_table_structure=False)
        self._converter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
        )

    def analyse(self, pdf_path: Path, *, pages: tuple[int, int]) -> dict[int, list[LayoutBlock]]:
        """Run Docling on a page range; collect labelled regions with top-left-origin bboxes."""
        document = self._converter.convert(pdf_path, page_range=pages).document
        heights = {no: page.size.height for no, page in document.pages.items()}
        blocks: dict[int, list[LayoutBlock]] = defaultdict(list)
        for item, _level in document.iterate_items():
            for prov in getattr(item, "prov", []) or []:
                bbox = prov.bbox.to_top_left_origin(page_height=heights[prov.page_no])
                blocks[prov.page_no].append(_block(item, [bbox.l, bbox.t, bbox.r, bbox.b]))
        return dict(blocks)


def _block(item: Any, bbox: list[float]) -> LayoutBlock:  # noqa: ANN401  # reason: docling item union
    label = getattr(getattr(item, "label", None), "value", "unknown")
    text = str(getattr(item, "text", "") or "")[:_MAX_BLOCK_TEXT]
    return LayoutBlock(label=label, bbox=[round(v, 2) for v in bbox], text=text)
