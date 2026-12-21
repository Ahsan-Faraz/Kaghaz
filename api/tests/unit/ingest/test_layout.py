from pathlib import Path

import pytest

from kaghaz.ingest.layout import DoclingLayoutAnalyzer

pytestmark = [
    pytest.mark.slow,  # loads the real Docling layout model (downloads it once)
    # Docling's own pydantic options emit DeprecationWarnings on access; not our code.
    pytest.mark.filterwarnings("ignore::DeprecationWarning"),
    # Windows without Developer Mode: the HF cache falls back to copies instead of symlinks.
    pytest.mark.filterwarnings("ignore:.*symlinks:UserWarning"),
]


def test_docling_layout_finds_regions_on_a_digital_page(tmp_path: Path, digital_pdf: bytes) -> None:
    pdf = tmp_path / "law.pdf"
    pdf.write_bytes(digital_pdf)

    blocks = DoclingLayoutAnalyzer().analyse(pdf, pages=(1, 1))

    assert set(blocks) == {1}
    assert blocks[1]
    assert all(len(b["bbox"]) == 4 for b in blocks[1])
