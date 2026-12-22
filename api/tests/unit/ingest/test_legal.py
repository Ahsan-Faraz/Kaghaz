import pytest

from kaghaz.ingest.legal import parse_units
from tests.unit.ingest.statute import rows

pytestmark = pytest.mark.unit


def _sections(units):
    return [u.position.levels.get("section") for u in units]


def test_sections_subsections_and_clauses_are_numbered() -> None:
    units = parse_units(
        rows(
            "*CHAPTER X",
            "*PART I",
            "*114. Return of income.— (1) Every person shall furnish a return.",
            "(2) A return shall be—",
            "(a) in the prescribed form; and",
            "3[(2A) The Board may extend the date.]",
        ),
        kind="law",
    )

    last = [(u.position.levels.get("section"), u.subsection, u.clause) for u in units[2:]]
    assert last == [("114", "1", None), ("114", "2", None), ("114", "2", "a"), ("114", "2A", None)]
    assert units[-1].position.levels["chapter"] == "X"
    assert units[-1].position.levels["part"] == "I"
    assert units[-1].position.section_title == "Return of income"


def test_wrapped_and_hyphenated_titles_are_complete() -> None:
    units = parse_units(
        rows(
            "*97. Disposal of asset between wholly-owned",
            "companies.— (1) Where a company disposes of an asset,",
        ),
        kind="law",
    )

    assert units[0].position.section_title == "Disposal of asset between wholly-owned companies"


def test_table_rows_and_backward_numbers_are_not_sections() -> None:
    units = parse_units(
        rows(
            "*114. Return of income.— Every person shall furnish a return.",
            "5. Where the holding 5% disposal of securities:",
            "*3. Goods listed in the table",
            "*87.03 Motor cars",
        ),
        kind="law",
    )

    assert set(_sections(units)) == {"114"}


def test_schedule_leaves_the_chapter_and_restarts_paragraphs() -> None:
    units = parse_units(
        rows(
            "*CHAPTER XIII",
            "*240. Savings.— Nothing shall affect earlier law.",
            "*THE FIRST SCHEDULE",
            "*Division II",
            "*1. Rates of tax.— The rate shall be as follows.",
        ),
        kind="law",
    )

    assert units[-1].position.levels == {"schedule": "FIRST", "division": "II", "section": "1"}


def test_sections_quoted_in_a_finance_act_are_not_its_own_sections() -> None:
    units = parse_units(
        rows(
            "5. Amendments of the Income Tax Ordinance, 2001 (XLIX of 2001).- In the",
            "(1) after section 64C, the following shall be inserted, namely:-",
            "“64D. Tax credit for integration.—(1) Any person may claim it.",
        ),
        kind="finance_act",
    )

    assert set(_sections(units)) == {"5"}


def test_contents_list_before_short_title_is_skipped() -> None:
    contents = [f"*{n}. Heading {n} {n + 20}" for n in range(1, 6)]
    law = ["*1. Short title.— This Act may be called the Synthetic Act."]
    body = [f"({n}) Sub-section text number {n}." for n in range(2, 40)]

    units = parse_units(rows(*contents, *law, *body), kind="law")

    assert units[0].rows[0].text.startswith("1. Short title")


def test_citation_of_a_schedule_on_its_own_line_is_not_a_heading() -> None:
    units = parse_units(
        rows(
            "*169. Final tax.— The tax is final as provided in rule 4 of",
            "*the Tenth Schedule.]",
            "*170. Refunds.— (1) A taxpayer may apply for a refund.",
        ),
        kind="law",
    )

    assert units[-1].position.levels == {"section": "170"}


@pytest.mark.parametrize(
    ("row", "number"),
    [
        ("*212A.- Authorized operator programme.- (1) The Board may", "212A"),
        ("*214. *** Return.– (1) Every registered person shall", "214"),
        ("*215. (1) Every parent entity shall file a report", "215"),
        ("*216. [Omitted.]", "216"),
    ],
)
def test_irregular_section_headings_are_recognised(row: str, number: str) -> None:
    units = parse_units(rows("*210. Delegation.— The Board may delegate.", row), kind="law")

    assert units[-1].position.levels["section"] == number
