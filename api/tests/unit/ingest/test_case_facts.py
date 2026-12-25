"""Facts read from the printed words of a judgment (made-up cases)."""

from datetime import date

import pytest

from kaghaz.core.enums import CaseTopic, Court, LawCode
from kaghaz.ingest.case_facts import (
    count_sections,
    find_case_no,
    find_court,
    find_date,
    read_case_facts,
)

pytestmark = pytest.mark.unit
TODAY = date(2026, 6, 1)
CASE = [
    "JUDGMENT SHEET",
    "IN THE LAHORE HIGH COURT, LAHORE",
    "W.P. No.00123 of 2021",
    "Sample Mills Limited Versus Federation of Pakistan",
    "Date of hearing: 02.03.2021",
    "Bank accounts were attached for recovery of tax under section 140(1) of the Ordinance.",
    "2. Recovery under section 140 of the Income Tax Ordinance, 2001 needs a notice under"
    " section 138 of the Income Tax Ordinance, 2001.",
    "3. The attachment is set aside and the recovery proceedings fail.",
]


def test_all_facts_of_a_case() -> None:
    facts = read_case_facts(CASE, today=TODAY)

    assert facts.court is Court.LAHORE_HIGH_COURT
    assert facts.case_no == "W.P. 00123/2021"
    assert facts.decided_on == date(2021, 3, 2)
    assert facts.topics == (CaseTopic.RECOVERY,)
    assert (facts.sections[0].law, facts.sections[0].number, facts.sections[0].count) == (
        LawCode.INCOME_TAX,
        "140",
        2,
    )


@pytest.mark.parametrize(
    ("heading", "court"),
    [
        ("IN THE SUPREME COURT OF PAKISTAN (against the Lahore High Court)", Court.SUPREME_COURT),
        ("FEDERAL CONSTITUTIONAL COURT OF PAKISTAN", Court.FEDERAL_CONSTITUTIONAL_COURT),
        ("IN THE HIGH COURT OF SINDH, KARACHI", Court.SINDH_HIGH_COURT),
        ("IN THE HIGH COURT OF HALOCHISTAN QUETTA", Court.BALOCHISTAN_HIGH_COURT),
        ("Appellate Tribunal Inland Revenue, Karachi", Court.APPELLATE_TRIBUNAL),
        ("A letter to a client", None),
    ],
)
def test_the_court_in_the_heading(heading: str, court: Court | None) -> None:
    assert find_court([heading]) is court


def test_the_case_appealed_from_is_not_the_case() -> None:
    head = ["Civil Petition No. 12-L of 2020", "(against the order passed in W.P. No. 9 of 2018)"]

    assert find_case_no(head) == "C.P. 12-L/2020"
    assert find_case_no(["(On appeal from W.P. No. 9 of 2018)"]) is None


@pytest.mark.parametrize(
    ("lines", "day"),
    [
        (["Date of hearing: 01.02.2020", "Announced in open Court on 5th March, 2020."], (3, 5)),
        (["Dates of hearing: 01.02.2020, 03.02.2020, 07.02.2020. Heard."], (2, 7)),
        (["JUDGMENT 09.04.2020. Counsel. Date of hearing By: letter dated 01.01.2020"], (4, 9)),
    ],
)
def test_the_day_of_the_decision(lines: list[str], day: tuple[int, int]) -> None:
    assert find_date(lines) == date(2020, *day)


@pytest.mark.parametrize(
    "line", ["Certified copy 23 JUN 2021", "letter dated 01.01.2020 was sent to the bank"]
)
def test_stamps_and_other_papers_are_not_the_decision(line: str) -> None:
    assert find_date([line]) is None


def test_a_date_in_the_future_is_a_misread_digit() -> None:
    facts = read_case_facts(["Announced in Court on 07.05.2028"], today=TODAY)

    assert facts.decided_on is None


@pytest.mark.parametrize(
    ("words", "number"),
    [
        ("section 122(5A)", "122"),
        ("section 214(C)", "214C"),
        ("section 177(a)", "177"),
        ("Section 236-K", "236K"),
        ("u/s 7E", "7E"),
    ],
)
def test_section_numbers_lose_only_their_subsection(words: str, number: str) -> None:
    (found,) = count_sections(f"{words} of the Income Tax Ordinance, 2001")

    assert (found.law, found.number) == (LawCode.INCOME_TAX, number)


def test_each_section_keeps_its_own_law_and_other_laws_are_left_out() -> None:
    text = (
        "sections 3 and 11 of the Sales Tax Act, 1990, section 14 of the Federal Excise Act"
        " and section 9 of the Code of Civil Procedure"
    )
    found = {(s.law, s.number) for s in count_sections(text)}

    assert found == {
        (LawCode.SALES_TAX, "3"),
        (LawCode.SALES_TAX, "11"),
        (LawCode.FEDERAL_EXCISE, "14"),
    }
