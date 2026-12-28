"""RAGAS faithfulness: the share of statements in an answer that its sources support.

RAGAS splits the answer into statements and asks a model about each one. It uses the same local
model as everything else, through our own adapter, so no text leaves the machine.
"""

import math
import os
from collections.abc import Sequence
from typing import Protocol, cast

from pydantic import BaseModel

from kaghaz.llm.adapter import LLM

_MAX_TOKENS = 2000


class Score(Protocol):
    """What RAGAS returns."""

    @property
    def value(self) -> float:
        """From 0 to 1, or not a number."""
        ...


class Metric(Protocol):
    """The part of a RAGAS metric that is used here."""

    async def ascore(
        self, *, user_input: str, response: str, retrieved_contexts: list[str]
    ) -> Score:
        """Score one answer."""
        ...


def load_faithfulness(llm: LLM) -> Metric:
    """The RAGAS metric on our model. Importing RAGAS takes long, so it happens here.

    Raises:
        RuntimeError: RAGAS would send usage statistics.
    """
    # RAGAS reports usage to its makers unless this is set before it is imported.
    os.environ["RAGAS_DO_NOT_TRACK"] = "true"
    from ragas._analytics import do_not_track  # noqa: PLC0415
    from ragas.llms.base import InstructorBaseRagasLLM  # noqa: PLC0415
    from ragas.metrics.collections import Faithfulness  # noqa: PLC0415

    if not do_not_track():
        raise RuntimeError("RAGAS usage statistics could not be turned off")

    class _OurModel(InstructorBaseRagasLLM):  # type: ignore[misc]  # RAGAS is not typed
        def generate(self, prompt: str, response_model: type[BaseModel]) -> BaseModel:
            raise NotImplementedError("only asynchronous calls are used")

        async def agenerate(self, prompt: str, response_model: type[BaseModel]) -> BaseModel:
            reply, _ = await llm.structured(
                response_model,
                prompt_id="ragas.faithfulness",
                system="Follow the instructions and reply in the requested form.",
                user=prompt,
                max_tokens=_MAX_TOKENS,
            )
            return reply

    return cast("Metric", Faithfulness(llm=_OurModel()))


async def score_faithfulness(
    metric: Metric, question: str, answer: str, passages: Sequence[str]
) -> float | None:
    """From 0 to 1, or ``None`` if RAGAS found no statement in the answer."""
    result = await metric.ascore(
        user_input=question, response=answer, retrieved_contexts=list(passages)
    )
    value = float(result.value)
    return None if math.isnan(value) else value
