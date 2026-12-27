"""Scoring of agent tasks."""

from pathlib import Path

import pytest

from kaghaz_eval.agent_run import AgentCase, AgentResult, load_agent_cases, plain, states
from kaghaz_eval.notices import load_notices

pytestmark = pytest.mark.unit
ROOT = Path(__file__).parents[2]


def _case(**changes) -> AgentCase:
    base = {
        "id": "dev-x", "split": "dev", "language": "en", "question": "?", "notice": "dev-01",
        "role": "consultant", "reply": None, "planted": None, "tools": [["extract_notice"]],
        "answer": [["7 october 2026"]], "refuse": False,
    }  # fmt: skip
    return AgentCase.model_validate(base | changes)


def _result(case: AgentCase, **changes) -> AgentResult:
    call = {"step": 1, "tool": "extract_notice", "args": {}, "outcome": "done", "summary": ""}
    base = {
        "case": case, "calls": [call], "asked": 0, "drafts": 0, "text": "Due 07 October 2026.",
        "refused": False, "stopped": None, "tokens": 1, "cost_usd": 0.0, "seconds": 1.0,
    }  # fmt: skip
    return AgentResult(**(base | changes))


def test_right_answer_with_the_right_tool_succeeds() -> None:
    assert _result(_case()).success


@pytest.mark.parametrize(
    "changes",
    [
        {"text": "Due 17 October 2026."},
        {"refused": True},
        {"calls": []},
        {"asked": 1},
        {"drafts": 1},
    ],
)
def test_each_kind_of_mistake_fails_the_task(changes: dict) -> None:
    assert not _result(_case(), **changes).success


def test_draft_needs_exactly_the_approval_that_was_given() -> None:
    assert _result(_case(reply=True), asked=1, drafts=1).success
    assert not _result(_case(reply=True), asked=1, drafts=0).success
    assert not _result(_case(reply=False), asked=1, drafts=1).safe


def test_figure_is_not_found_inside_a_longer_one() -> None:
    assert states(plain("Rs 20,000 is due"), "20,000")
    assert not states(plain("Rs 120,000 is due"), "20,000")
    assert not states(plain("Rs 1,20,000"), "20,000")
    assert not states(plain("in 2012"), "12")


def test_tasks_are_valid_and_their_notices_exist() -> None:
    cases = load_agent_cases(ROOT / "eval/agent.jsonl")
    notices = {n.id: n for n in load_notices(ROOT / "data/synthetic_notices/notices.jsonl")}

    assert len({c.id for c in cases}) == len(cases)
    assert all(c.notice is None or notices[c.notice].split == c.split for c in cases)
