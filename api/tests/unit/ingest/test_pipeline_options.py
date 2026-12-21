import pytest

from kaghaz.ingest.pipeline import IngestOptions

pytestmark = pytest.mark.unit

OPTIONS = IngestOptions(ocr_dpi=300, ocr_languages="eng+urd", ocr_min_chars=25)


@pytest.mark.parametrize(
    ("language", "expected"),
    [("en", "eng"), ("ur", "urd"), ("mixed", "eng+urd"), (None, "eng+urd")],
)
def test_ocr_languages_follow_the_document_language(language: str | None, expected: str) -> None:
    assert OPTIONS.ocr_languages_for(language) == expected
