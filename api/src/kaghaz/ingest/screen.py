"""Second look at an upload by the local model, for attacks worded in ways no rule knows."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from kaghaz.llm.adapter import LLM, Usage
from kaghaz.prompts import load_prompt
from kaghaz.security.injection import Finding, clean

SCREEN_PROMPT_VERSION = 1
MODEL_RULE = "model_suspects"
_MAX_TOKENS = 300
_MIN_QUOTE = 8  # letters; anything shorter could be found in every document


class Suspicion(BaseModel):
    """What the model finds in the whole letter."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    planted: bool
    quote: str | None


class Judgement(BaseModel):
    """What the model says about that one sentence on its own."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    meaning: str
    about: Literal["letter", "taxpayer", "case", "program"]


async def screen(llm: LLM, masked: str) -> tuple[list[Finding], Usage]:
    """Ask whether a letter contains a sentence written for a program.

    Two small questions work better than one: the model first finds a suspicious sentence, then
    judges it alone. An honest letter usually needs only the first. The model must quote the
    sentence, and code checks that the letter really contains it.

    The check runs before any other model call on the document. It can itself be fooled, so it
    only adds to the rules and never clears what they found.

    Args:
        llm: The language model.
        masked: The letter after ``mask_document``, no longer than one call can hold.

    Returns:
        One finding or none, and the cost. The page is 1: masked text has no page numbers.

    Raises:
        UpstreamUnavailableError: The model gave no usable reply. Treat the letter as unchecked.
    """
    text = _as_data(clean(masked))
    reply, usage = await _ask(llm, Suspicion, "injection", f"<letter>\n{text}\n</letter>")
    quote = " ".join((reply.quote or "").split())
    if not reply.planted or len(_flat(quote)) < _MIN_QUOTE or _flat(quote) not in _flat(text):
        return [], usage
    judged, more = await _ask(llm, Judgement, "planted", f"<sentence>{_as_data(quote)}</sentence>")
    if judged.about != "program":
        return [], usage + more
    return [Finding(MODEL_RULE, 1, quote[:200])], usage + more


async def _ask[T: BaseModel](llm: LLM, output: type[T], name: str, user: str) -> tuple[T, Usage]:
    prompt = load_prompt(name, SCREEN_PROMPT_VERSION)
    return await llm.structured(
        output,
        prompt_id=prompt.prompt_id,
        system=prompt.text,
        user=user,
        max_tokens=_MAX_TOKENS,
    )


def _as_data(text: str) -> str:
    """The letter cannot close the tag it is wrapped in."""
    return text.replace("<", "‹").replace(">", "›")  # noqa: RUF001  # reason: look-alikes on purpose


def _flat(text: str) -> str:
    return "".join(c for c in text.casefold() if c.isalnum())
