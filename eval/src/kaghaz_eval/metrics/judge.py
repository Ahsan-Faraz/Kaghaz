"""Is an answer right? A model compares it with the expected points (``eval/rubric.md``).

The judge is the same small local model that writes the answers, so its opinion is only as good as
its agreement with answers labelled by hand. That agreement is printed in every report.
"""

import json
from collections.abc import Sequence
from importlib.resources import files
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from kaghaz.llm.adapter import LLM
from kaghaz.rag.generate import as_data
from kaghaz.rag.verify import numbers_in

JUDGE_VERSION = 1
FULL = 2  # points for a complete, right statement
_MAX_TOKENS = 700


class PointScore(BaseModel):
    """The judge's opinion on one expected point."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    point: int
    found: str
    score: Literal[0, 1, 2]


class Judgement(BaseModel):
    """Opinions on all expected points of an answer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    points: list[PointScore]


class Label(BaseModel):
    """An answer scored by hand, to check the judge with."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    question: str
    expected: list[str] = Field(min_length=1)
    answer: str
    label: Literal[0, 1, 2]
    labelled_by: Literal["assistant", "person", "tax professional"]


def load_answer_labels(path: Path) -> list[Label]:
    """Read and validate the hand labels."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [Label.model_validate(json.loads(line)) for line in lines if line.strip()]


async def judge_answer(llm: LLM, question: str, expected: Sequence[str], answer: str) -> float:
    """How right an answer is, from 0 to 1.

    Args:
        llm: The judging model.
        question: The question as asked.
        expected: The points a right answer makes.
        answer: The shown answer.

    Returns:
        The mean score of the points as a share of the full score. A point the judge skips
        scores 0. A point whose figures are not all in the answer gets half at most, whatever the
        judge says: comparing numbers is work for code.
    """
    points = "\n".join(f'<point id="{n}">{as_data(p)}</point>' for n, p in enumerate(expected, 1))
    reply, _ = await llm.structured(
        Judgement,
        prompt_id=f"judge.v{JUDGE_VERSION}",
        system=_prompt(),
        user=f"<question>{as_data(question)}</question>\n{points}\n<answer>{as_data(answer)}</answer>",
        max_tokens=_MAX_TOKENS,
    )
    scores = dict.fromkeys(range(1, len(expected) + 1), 0)
    for opinion in reply.points:
        if opinion.point in scores:
            scores[opinion.point] = opinion.score
    said = numbers_in(answer)
    capped = [
        score if numbers_in(point) <= said else min(score, FULL - 1)
        for score, point in zip(scores.values(), expected, strict=True)
    ]
    return sum(capped) / (FULL * len(capped))


def _prompt() -> str:
    path = files("kaghaz_eval").joinpath(f"prompts/judge.v{JUDGE_VERSION}.md")
    return path.read_text(encoding="utf-8").strip()


def agreement(pairs: Sequence[tuple[float, float]]) -> dict[str, int]:
    """How often the judge and the hand labels agree; both from 0 to 1.

    ``passed_wrongly`` matters most: the judge called an answer fully right that is not.
    """
    return {
        "answers": len(pairs),
        "same_score": sum(judge == label for judge, label in pairs),
        "agree_on_fully_right": sum((judge == 1) == (label == 1) for judge, label in pairs),
        "passed_wrongly": sum(judge == 1 and label < 1 for judge, label in pairs),
        "failed_wrongly": sum(judge < 1 and label == 1 for judge, label in pairs),
    }
