import uuid
from datetime import date

import pytest

from kaghaz.ingest.amendments import Action, ActPassage, Amendment, law_code, parse_amendments
from kaghaz.ingest.versions import Edition, close_editions, most_specific

pytestmark = pytest.mark.unit
TITLE = "Amendments of the Synthetic Tax Ordinance, 2001 (XLIX of 2001)"


def _parse(*texts: str, title: str = TITLE) -> list[tuple[dict[str, str], Action]]:
    passages = [ActPassage(uuid.uuid4(), title, text) for text in texts]
    return [(dict(a.place), a.action) for a in parse_amendments(passages)]


def test_amended_omitted_and_inserted_sections_are_read() -> None:
    found = _parse(
        "(1) in section 6A, after sub-section (2), a new sub-section shall be added; "
        "(2) section 7E shall be omitted; (3) for section 64D, the following shall be substituted; "
        "(4) after section 53, the following new section shall be inserted, namely:— “53A. Rates.—"
    )

    assert found == [
        ({"section": "6A"}, Action.AMENDED),
        ({"section": "7E"}, Action.OMITTED),
        ({"section": "64D"}, Action.AMENDED),
        ({"section": "53A"}, Action.INSERTED),
    ]


def test_numbering_inside_quoted_law_is_not_an_instruction() -> None:
    found = _parse(
        "(1) in section 5, x; (2) in section 21, add: “(1) in section 99 of that law… "
        "(90) in section 55, as quoted” (3) in section 22, a word is omitted;",
    )

    assert [place["section"] for place, _ in found] == ["5", "21", "22"]


def test_sequence_continues_across_passages() -> None:
    found = _parse("(1) in section 5, a word is added;", "(1) in section 9, x; (2) in section 6, y")

    assert [place for place, _ in found] == [{"section": "5"}, {"section": "6"}]


def test_schedule_instructions_name_part_and_division() -> None:
    passages = [
        ActPassage(
            uuid.uuid4(), TITLE, "(1) in the First Schedule,— (a) in Part I,— in Division II"
        ),
        ActPassage(uuid.uuid4(), TITLE, "(b) in Part IV,— for Division X, the following"),
    ]

    places = [dict(a.place) for a in most_specific(parse_amendments(passages))]

    assert places == [
        {"schedule": "FIRST", "part": "I", "division": "II"},
        {"schedule": "FIRST", "part": "IV", "division": "X"},
    ]


def test_sections_of_the_act_that_change_no_law_are_ignored() -> None:
    assert _parse("(1) in section 5, x", title="Short title and commencement") == []


def test_law_code_is_the_same_for_every_edition() -> None:
    assert (
        law_code("Synthetic Tax Act, 1990 (updated up to 30.06.2026)") == "synthetic-tax-act-1990"
    )
    act = Amendment("synthetic-tax-ordinance-2001", (), Action.AMENDED, uuid.uuid4())
    assert law_code("Synthetic Tax Ordinance, 2001") == act.law_code


def test_edition_ends_the_day_before_the_next_one_starts() -> None:
    old = Edition(uuid.uuid4(), "a", date(2025, 7, 1))
    new = Edition(uuid.uuid4(), "a", date(2026, 7, 1))
    other = Edition(uuid.uuid4(), "b", date(2025, 7, 1))

    closed = {e.document_id: e for e in close_editions([new, other, old])}

    assert closed[old.document_id].effective_to == date(2026, 6, 30)
    assert closed[old.document_id].tax_years == (2026, 2026)
    assert closed[new.document_id].tax_years == (2027, None)
    assert closed[other.document_id].tax_years == (2026, None)
