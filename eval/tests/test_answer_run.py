from pathlib import Path

import pytest

from kaghaz.core.errors import UpstreamUnavailableError
from kaghaz.llm.adapter import LLM
from kaghaz.llm.providers.fake import FakeProvider
from kaghaz.rag.schemas import SearchText
from kaghaz_eval import answer_run
from kaghaz_eval.answer_run import AnswerResult, Progress, Ranked, answer_case, find_problem
from kaghaz_eval.metrics.generation import score_answer

from .test_generation_metrics import _answer, _case

pytestmark = pytest.mark.unit


class _Session:
    async def rollback(self) -> None: ...


async def _run(monkeypatch: pytest.MonkeyPatch, reply: str, *, refuse: bool) -> AnswerResult:
    async def _sources(*_: object, **__: object) -> list[object]:
        return list(_answer("x").sources)

    async def _broken(*_: object, **__: object) -> None:
        raise UpstreamUnavailableError("no usable answer")

    monkeypatch.setattr(answer_run, "choose_sources", _sources)
    monkeypatch.setattr(answer_run, "answer_from_sources", _broken)
    case = _case()
    if refuse:
        case = case.model_copy(update={"should_refuse": True, "expected_passages": []})
    ranked = Ranked(SearchText(case.question, None), [])
    llm = LLM(FakeProvider(lambda _request: reply), timeout_seconds=5)
    return await answer_case(_Session(), case, ranked, llm, None)  # type: ignore[arg-type]


@pytest.mark.parametrize("refuse", [True, False])
async def test_an_unusable_reply_is_a_wrong_answer_never_a_refusal(
    monkeypatch: pytest.MonkeyPatch, refuse: bool
) -> None:
    result = await _run(monkeypatch, '{"ok": true}', refuse=refuse)

    assert result.failed
    assert not result.score.refusal_right
    assert find_problem(result) == "the model gave no usable reply"


async def test_a_model_that_is_down_stops_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(UpstreamUnavailableError):
        await _run(monkeypatch, "nonsense", refuse=False)


def test_a_broken_run_goes_on_where_it_stopped(tmp_path: Path) -> None:
    case, answer = _case(), _answer("The levy is 3%.")
    result = AnswerResult(case, SearchText("q", None), answer, score_answer(case, answer))
    progress = Progress(tmp_path, "code 1")
    progress.write(result)

    assert progress.read(case) == result
    assert Progress(tmp_path, "code 2").read(case) is None
    progress.clear([case])
    assert progress.read(case) is None
