"""Scoring a confirmed mistake that is asked again as a task."""

import uuid
from typing import Any

import pytest

from kaghaz.agent.graph import first_state
from kaghaz.agent.law_tools import NO_DOCUMENT
from kaghaz.agent.state import AgentState, dump_sources
from kaghaz.rag.schemas import RetrievedChunk
from kaghaz_eval.regressions import RegressionResults, combine
from kaghaz_eval.schemas import GoldenCase, Passage
from kaghaz_eval.task_run import score_task

pytestmark = pytest.mark.unit
LAW = "Synthetic Levy Act, 1990"
COMPARED = "Changes in section 5(1) of the Synthetic Levy Act between tax years 2026 and 2027."


def _case(year: int = 2027) -> GoldenCase:
    return GoldenCase(
        id="t",
        asked_as="task",
        question="What changed in section 5?",
        language="en",
        tax_year=year,
        expected_answer=["4%"],
        expected_passages=[Passage(law=LAW, section="5", contains="four percent")],
        tags=[],
    )


def _state(text: str | None, *, source: str = COMPARED, outcome: str = "done") -> AgentState:
    state = first_state("q", language="en", tax_year=2026, assumed=False, years=[2026, 2027])
    chunk = RetrievedChunk(uuid.uuid4(), NO_DOCUMENT, "Comparison", {}, source, 0, 0, 1.0)
    state["retrieved"] = dump_sources([chunk])
    args = {"law": "income_tax", "section": "5", "year_a": 2026, "year_b": 2027}
    state["tool_calls"] = [
        {"step": 1, "tool": "compare_versions", "args": args, "outcome": outcome, "summary": ""}
    ]
    if text:
        claim: dict[str, Any] = {
            "text": text, "citations": [1], "verdict": "supported", "reason": "", "condition": None,
        }  # fmt: skip
        state["answer"] = {"claims": [claim], "refusal": None, "clarifying_question": None}
    return state


def _problem(case: GoldenCase, state: AgentState) -> str | None:
    result = score_task(case, state)
    return combine(RegressionResults(), [result], fingerprint="", config={}).cases["t"].problem


def test_comparing_the_right_section_in_the_right_years_passes() -> None:
    assert _problem(_case(), _state("The rate is now 4%.")) is None


@pytest.mark.parametrize(
    ("year", "state", "problem"),
    [
        (2027, _state("The rate is now 9%."), "expected 4%"),
        (2025, _state("The rate is now 4%."), "used tax year 2026 instead of 2025"),
        (2027, _state("The rate is now 4%.", outcome="failed"), "used tax year 2026"),
        (2026, _state("It is 4%.", source=COMPARED.replace("5(1)", "50")), "does not cite"),
        (2026, _state(None), "refused"),
    ],
)
def test_each_kind_of_mistake_is_named(year: int, state: AgentState, problem: str) -> None:
    found = _problem(_case(year), state)

    assert found is not None
    assert problem in found
