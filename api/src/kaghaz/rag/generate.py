"""Grounded answer generation with structured citations."""

from collections.abc import Sequence

from kaghaz.core.types import TaxYear
from kaghaz.llm.adapter import LLM, Usage
from kaghaz.prompts import load_prompt
from kaghaz.rag.language import Language
from kaghaz.rag.schemas import CheckedClaim, DraftAnswer, RetrievedChunk

PROMPT_VERSION = 3
_MAX_TOKENS = 800


def as_data(text: str) -> str:
    """Untrusted text that cannot open or close one of our tags."""
    return text.replace("<", "&lt;")


def render_sources(sources: Sequence[RetrievedChunk], numbers: Sequence[int]) -> str:
    """The chosen sources (1-based) as numbered, delimited data."""
    return "\n".join(
        f'<document id="{n}">\n{as_data(sources[n - 1].text)}\n</document>' for n in numbers
    )


async def generate_answer(
    llm: LLM,
    question: str,
    sources: Sequence[RetrievedChunk],
    *,
    language: Language,
    tax_year: TaxYear,
    rejected: Sequence[CheckedClaim] = (),
) -> tuple[DraftAnswer, Usage]:
    """Write claims with citations from the sources only.

    Args:
        llm: The language model.
        question: The question, with identifiers already masked.
        sources: Passages in force for the tax year, best first.
        language: Language to answer in.
        tax_year: The year the passages apply to.
        rejected: Claims of an earlier draft that failed the check, to do better this time.

    Returns:
        The draft and its cost. Nothing in it is trustworthy before ``verify_claims``.
    """
    prompt = load_prompt("answer", PROMPT_VERSION)
    user = (
        f"{render_sources(sources, range(1, len(sources) + 1))}\n\n"
        f"The documents are the law for tax year {tax_year}.\n"
        f"Answer language: {language}\n"
        f"<question>{as_data(question)}</question>"
    )
    if rejected:
        user += "\n\nRejected claims:\n" + "\n".join(
            f"<rejected>{as_data(c.text)}</rejected>\n<checked>{as_data(c.reason)}</checked>"
            for c in rejected
        )
    return await llm.structured(
        DraftAnswer,
        prompt_id=prompt.prompt_id,
        system=prompt.text,
        user=user,
        max_tokens=_MAX_TOKENS,
    )
