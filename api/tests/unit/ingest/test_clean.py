import pytest

from kaghaz.ingest.clean import body_rows, strip_markers
from tests.unit.ingest.statute import line

pytestmark = pytest.mark.unit


def _texts(lines, min_confidence=0.6):
    return [r.text for r in body_rows(lines, min_confidence=min_confidence)]


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("exceeds 3[five] million Rupees.]", "exceeds five million Rupees."),
        ("44a,94,130[25D. Review of value", "25D. Review of value"),
        ("1[(13) On receipt of 2[the] order]", "(13) On receipt of the order"),
        ("S.R.O. 12(I)/2024 [see note]", "S.R.O. 12(I)/2024 [see note]"),
        ("section 7 applies", "section 7 applies"),
    ],
)
def test_amendment_markers_are_removed_but_numbers_and_real_brackets_stay(raw, clean) -> None:
    assert strip_markers(raw) == clean


def test_fragments_on_one_baseline_become_one_row() -> None:
    lines = [line("every company;", x=120, y=300), line("(a)", x=72, y=301)]

    result = body_rows(lines, min_confidence=0.6)

    assert [r.text for r in result] == ["(a) every company;"]
    assert result[0].bbox == (72, 300, 320, 311)


def test_footnotes_with_repealed_wording_are_dropped() -> None:
    body = [line(f"Body sentence number {i} of the law.", y=200 + i * 12) for i in range(6)]
    notes = [
        line("1 Substituted by the Finance Act, 2019. The earlier text read:", y=600, size=8),
        line("“the rate shall be ninety per cent”", y=610, size=8),
    ]

    assert not any("ninety" in t for t in _texts(body + notes))


def test_footnotes_continued_on_the_next_page_are_dropped() -> None:
    page1 = [line(f"Body sentence {i} of the law here.", y=200 + i * 12) for i in range(6)]
    page1.append(line("1 Section 5 omitted by the Finance Act, 2010:", y=600, size=8))
    page2 = [line("Body on the second page.", page=2, y=200)]
    page2.append(line("“old wording carried over”", page=2, y=600, size=8))

    assert _texts(page1 + page2)[-1] == "Body on the second page."


def test_small_print_table_without_notes_is_kept() -> None:
    lines = [line(f"Body sentence {i} of the law here.", y=200 + i * 12) for i in range(6)]
    lines.append(line("1 Inserted by the Finance Act, 2010.", y=600, size=6))
    lines += [line("Tea 09.02 five per cent", page=3, y=200 + i * 12, size=8) for i in range(3)]

    assert _texts(lines).count("Tea 09.02 five per cent") == 3


def test_running_heads_and_page_numbers_are_dropped() -> None:
    lines = []
    for page in range(1, 5):
        lines += [
            line("Synthetic Tax Act, 1990", page=page, y=35),
            line(f"Provision number {page} applies.", page=page, y=300),
            line(str(page), page=page, y=800),
        ]

    assert _texts(lines) == [f"Provision number {n} applies." for n in range(1, 5)]


def test_repeated_part_heading_far_apart_is_kept() -> None:
    lines = []
    for page in range(1, 40):
        lines.append(line(f"Provision {page} applies here.", page=page))
        if page in (3, 15, 30):
            lines.append(line("PART I", page=page, y=60, bold=True))

    assert _texts(lines).count("PART I") == 3


def test_illegible_ocr_and_watermarks_are_dropped() -> None:
    lines = [
        line("Readable scanned text.", size=None, confidence=0.9),
        line("ot VHA Flotutn oF", y=320, size=None, confidence=0.2),
        line("..", y=340, size=24),
    ]

    assert _texts(lines) == ["Readable scanned text."]


def test_repealed_table_printed_larger_than_the_body_is_dropped_across_pages() -> None:
    lines = [line(f"Body sentence {i} of the law here.", y=200 + i * 12) for i in range(6)]
    lines += [
        line(
            "1 Table substituted by the Finance Act, 2024. The substituted Table read as follows:",
            y=400,
            size=11,
        ),
        line("Where income exceeds Rs. 400,000 the old rate", y=412, size=11),
        line("Current law on the second page.", page=2, y=200),
        line("old rate continued: Rs. 1,000", page=2, y=400, size=11),
    ]

    assert _texts(lines)[-1] == "Current law on the second page."
    assert not any("old rate" in t for t in _texts(lines))
