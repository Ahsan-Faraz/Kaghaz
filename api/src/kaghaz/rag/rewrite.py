"""Turn an Urdu or Roman Urdu question into an English one for searching.

The stored law is in English. The rewrite is used only to find passages: the answer is written
and checked against the user's own question, so a poor rewrite can cost a passage but cannot
change a fact.
"""

from dataclasses import dataclass

import structlog
from pydantic import BaseModel, ConfigDict, Field

from kaghaz.core.errors import UpstreamUnavailableError
from kaghaz.llm.adapter import LLM, Usage
from kaghaz.prompts import load_prompt
from kaghaz.rag.generate import as_data
from kaghaz.rag.language import detect_language, normalise_roman_urdu
from kaghaz.rag.verify import numbers_in, urdu_numbers_as_digits

log = structlog.get_logger(__name__)
PROMPT_VERSION = 1
_MAX_TOKENS = 200
_MAX_CHARS = 400


class EnglishQuestion(BaseModel):
    """What the model must return."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    english: str = Field(min_length=3, max_length=_MAX_CHARS)


@dataclass(frozen=True, slots=True)
class SearchText:
    """What to search for: the question as asked and, if it was not English, its translation."""

    original: str
    english: str | None = None

    @property
    def best(self) -> str:
        """The wording closest to the law's own: used to rank passages."""
        return self.english or self.original


async def rewrite_question(llm: LLM, question: str) -> tuple[SearchText, Usage]:
    """An English version of an Urdu or Roman Urdu question; English ones are left alone.

    Args:
        llm: The language model.
        question: The question, with identifiers already masked.

    Returns:
        The texts to search with and the cost. If the model fails or invents a number, only the
        original is used: searching with it is worse, but still possible.
    """
    language = detect_language(question)
    if language == "en":
        return SearchText(question), Usage()
    asked = normalise_roman_urdu(question) if language == "roman_ur" else question
    # The model misreads number words ("do saal" came back as "1 year"), but not digits.
    asked = urdu_numbers_as_digits(asked)
    prompt = load_prompt("rewrite", PROMPT_VERSION)
    try:
        reply, usage = await llm.structured(
            EnglishQuestion,
            prompt_id=prompt.prompt_id,
            system=prompt.text,
            user=f"<question>{as_data(asked)}</question>",
            max_tokens=_MAX_TOKENS,
        )
    except UpstreamUnavailableError:
        log.warning("rewrite_failed", language=language)
        return SearchText(question), Usage()
    invented = numbers_in(reply.english) - numbers_in(question)
    if invented:
        log.warning("rewrite_rejected", language=language, invented_numbers=len(invented))
        return SearchText(question), usage
    return SearchText(question, reply.english), usage
