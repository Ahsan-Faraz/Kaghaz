"""Comparing editions and counting days."""

import json
import re
import uuid
from datetime import date

import pytest
from pydantic import ValidationError

from kaghaz.agent import law_tools
from kaghaz.agent.law_tools import NO_DOCUMENT, LawTools
from kaghaz.agent.tools import CHOSEN, CalculateDeadline, CompareVersions, Decision
from kaghaz.rag.schemas import RetrievedChunk

pytestmark = pytest.mark.unit
ASK = CompareVersions(
    tool="compare_versions", law="income_tax", section="5", year_a=2026, year_b=2025
)

SCHEMA = Decision.model_json_schema()


class _Session:
    async def rollback(self) -> None:
        """Nothing is open."""


def _part(body: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=uuid.uuid7(), document_id=uuid.uuid7(), document_title="Act",
        hierarchy={"section": "5"}, text=f"Act > Section 5\n{body}", page_start=1, page_end=1,
        score=1.0,
    )  # fmt: skip


def _tools() -> LawTools:
    return LawTools(_Session(), None, None, date(2026, 6, 10))


def _editions(monkeypatch: pytest.MonkeyPatch, by_year: dict[int, list[str]]) -> list[str]:
    """Store made-up editions; returns the list of sections that get asked for."""
    asked = []

    async def parts(_session, _law, section, *, year, limit) -> list[RetrievedChunk]:
        asked.append(section)
        return [_part(body) for body in by_year.get(year.value, [])][:limit]

    monkeypatch.setattr(law_tools, "get_section_parts", parts)
    return asked


async def test_comparison_names_what_changed_in_each_year(monkeypatch) -> None:
    _editions(
        monkeypatch,
        {2025: ["Tax is due. The rate is 5%."], 2026: ["Tax is due. The rate is 9%."]},
    )

    result = await _tools().compare_versions(ASK)

    assert 'In 2025: "Tax is due. The rate is 5%."' in result.summary
    assert 'In 2026: "Tax is due. The rate is 9%."' in result.summary
    assert [s.document_id for s in result.sources] == [NO_DOCUMENT]


async def test_change_at_the_end_of_a_long_sentence_is_shown(monkeypatch) -> None:
    long = "word " * 200
    _editions(monkeypatch, {2025: [f"{long}within 30 days"], 2026: [f"{long}within 60 days"]})

    result = await _tools().compare_versions(ASK)

    assert "within 30 days" in result.summary
    assert "within 60 days" in result.summary
    assert len(result.summary) < 500


async def test_cut_change_says_that_the_law_goes_on(monkeypatch) -> None:
    _editions(monkeypatch, {2025: ["Tax is due."], 2026: [f"Tax is due. {'more ' * 400}"]})

    result = await _tools().compare_versions(ASK)

    assert "[cut here, the law goes on]" in result.summary


async def test_many_changes_are_counted(monkeypatch) -> None:
    same = " same same same same same same same same same same"
    _editions(
        monkeypatch,
        {year: [" ".join(f"{year}{n}{same}" for n in range(9))] for year in (2025, 2026)},
    )

    result = await _tools().compare_versions(ASK)

    assert "3 more changes are not listed." in result.summary


async def test_spacing_and_capitals_are_not_a_change(monkeypatch) -> None:
    _editions(monkeypatch, {2025: ["The  rate1[ is 5%]."], 2026: ["the rate is\n5%."]})

    result = await _tools().compare_versions(ASK)

    assert result.summary.endswith("is the same in tax years 2025 and 2026.")


async def test_change_far_into_a_long_section_is_found(monkeypatch) -> None:
    asked = _editions(
        monkeypatch,
        {year: [*["Same text."] * 71, f"The fee is {year - 2000}."] for year in (2025, 2026)},
    )

    result = await _tools().compare_versions(ASK)

    assert 'The fee is 26."' in result.summary
    assert result.unchanged is None
    assert asked == ["5", "5"]


async def test_section_too_long_to_read_whole_is_not_called_the_same(monkeypatch) -> None:
    _editions(monkeypatch, {year: ["Same text."] * 101 for year in (2025, 2026)})

    result = await _tools().compare_versions(ASK)

    assert not result.ok
    assert "too long to compare" in result.summary
    assert result.sources == []


async def test_subsection_is_compared_within_its_whole_section(monkeypatch) -> None:
    asked = _editions(monkeypatch, {2025: ["(1) One.", "(2) Two."], 2026: ["(1) One.", "(2) Ten."]})

    result = await _tools().compare_versions(ASK.model_copy(update={"section": "5(1)"}))

    assert asked == ["5", "5"]
    assert result.summary.startswith("Changes in section 5 of the Income Tax Ordinance")


async def test_same_text_is_marked_so_no_model_has_to_judge_it(monkeypatch) -> None:
    _editions(monkeypatch, {2025: ["Tax is due."], 2026: ["Tax is due."]})

    result = await _tools().compare_versions(ASK)

    assert result.unchanged == {
        "chunk_id": str(result.sources[0].chunk_id),
        "section": "5",
        "law": "Income Tax Ordinance",
        "years": [2025, 2026],
    }


async def test_moved_footnote_number_is_not_a_change(monkeypatch) -> None:
    _editions(
        monkeypatch,
        {
            2025: ["Tax is due. 300(5) The Board may act."],
            2026: ["Tax is due. 315(5) The Board may act."],
        },
    )

    assert (await _tools().compare_versions(ASK)).unchanged


async def test_changed_reference_to_another_section_is_a_change(monkeypatch) -> None:
    _editions(
        monkeypatch,
        {
            2025: ["Notice under section 122(9) is due."],
            2026: ["Notice under section 124(9) is due."],
        },
    )

    result = await _tools().compare_versions(ASK)

    assert "124(9)" in result.summary


async def test_missing_edition_is_said_not_guessed(monkeypatch) -> None:
    _editions(monkeypatch, {2026: ["The rate is 9%."]})

    result = await _tools().compare_versions(ASK)

    assert not result.ok
    assert "not stored for tax year 2025" in result.summary


@pytest.mark.parametrize(
    ("days", "said"),
    [(15, "20 June 2026, which is 10 days from today"), (1, "06 June 2026, which is 4 days ago")],
)
def test_deadline_is_counted_by_code(days: int, said: str) -> None:
    asked = CalculateDeadline(tool="calculate_deadline", issue_date=date(2026, 6, 5), days=days)

    assert said in _tools().deadline(asked).summary


@pytest.mark.parametrize(
    "action",
    [
        {"tool": "send_email", "to": "x"},
        {"tool": "get_section", "law": "income_tax", "section": "5; DROP", "tax_year": None},
        {"tool": "calculate_deadline", "issue_date": "2026-06-05", "days": 100000},
        {"tool": "draft_reply", "notice_id": "someone-else"},
    ],
)
def test_unknown_tools_and_arguments_are_rejected(action: dict) -> None:
    with pytest.raises(ValidationError):
        CHOSEN.validate_python(action)


def test_form_uses_no_pattern_that_ollama_cannot_read() -> None:
    assert "\\" not in "".join(re.findall(r'"pattern": "(.*?)"', json.dumps(SCHEMA)))
