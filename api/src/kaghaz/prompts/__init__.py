"""Versioned prompt templates (data files). Load with load_prompt(name, version)."""

from dataclasses import dataclass
from functools import cache
from importlib.resources import files


@dataclass(frozen=True, slots=True)
class Prompt:
    """A prompt template and the id logged with every call that uses it."""

    prompt_id: str
    text: str


@cache
def load_prompt(name: str, version: int) -> Prompt:
    """Read ``<name>.v<version>.md``. Published versions are never edited; add a new one."""
    prompt_id = f"{name}.v{version}"
    text = files(__name__).joinpath(f"{prompt_id}.md").read_text(encoding="utf-8")
    return Prompt(prompt_id, text.strip())
