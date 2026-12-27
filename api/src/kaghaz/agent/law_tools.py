"""Tools that read published law. They change nothing and see no uploads."""

import re
import uuid
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher

from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.agent.tools import (
    LAW_TITLES,
    CalculateDeadline,
    CompareVersions,
    GetSection,
    SearchLaw,
    ToolResult,
)
from kaghaz.core.deadlines import calculate_deadline, days_left
from kaghaz.core.types import TaxYear
from kaghaz.rag.pipeline import AnswerOptions, Models, find_sources
from kaghaz.rag.schemas import RetrievedChunk, SearchText
from kaghaz.rag.sections import get_section_parts
from kaghaz.rag.timefilter import TaxYearChoice

NO_DOCUMENT = uuid.UUID(int=0)  # a result worked out by code is not printed anywhere
_SEARCH_SOURCES = 4  # per search: an agent may search several times
_COMPARED_PARTS = 12
_MAX_CHANGES = 6
_CHANGE_CHARS = 300
_CONTEXT = 8  # words
_FOOTNOTE = re.compile(r"(?<=[^\W\d])\d{1,3}(?=\[)|(?<=[;,.)\]])\d{1,3}(?=\[)")
_BRACKET = re.compile(r"[\[\]]")
_PEEK_CHARS = 220


@dataclass(frozen=True, slots=True)
class LawTools:
    """Law tools bound to one request."""

    session: AsyncSession
    models: Models
    options: AnswerOptions
    today: date

    async def search_law(self, asked: SearchLaw, *, year: TaxYear) -> ToolResult:
        """Hybrid search and reranking, in the edition of ``year``."""
        options = AnswerOptions(self.options.candidates, _SEARCH_SOURCES, self.options.min_score)
        choice = TaxYearChoice(year, assumed=False, mentioned=(year,))
        sources, refusal = await find_sources(
            self.session, SearchText(asked.query), self.models, year=choice, options=options
        )
        if refusal:
            return ToolResult(f"Nothing found for tax year {year}.", ok=False)
        return ToolResult(f"Found for tax year {year}: {_headings(sources)}", sources)

    async def get_section(self, asked: GetSection, *, year: TaxYear) -> ToolResult:
        """One section, in the edition of ``year``."""
        law = LAW_TITLES[asked.law]
        parts = await get_section_parts(self.session, law, asked.section, year=year)
        await self.session.rollback()  # the model is slow: leave no transaction open
        if not parts:
            return ToolResult(
                f"Section {asked.section} of the {law} is not stored for tax year {year}.",
                ok=False,
            )
        return ToolResult(f"Read for tax year {year}: {_headings(parts)}", parts)

    async def compare_versions(self, asked: CompareVersions) -> ToolResult:
        """What code finds different between two editions of a section."""
        law, years = LAW_TITLES[asked.law], sorted({asked.year_a, asked.year_b})
        if len(years) == 1:
            return ToolResult("Two different tax years are needed.", ok=False)
        editions = [
            await get_section_parts(
                self.session, law, asked.section, year=TaxYear(year), limit=_COMPARED_PARTS
            )
            for year in years
        ]
        await self.session.rollback()
        for year, parts in zip(years, editions, strict=True):
            if not parts:
                return ToolResult(
                    f"Section {asked.section} of the {law} is not stored for tax year {year}.",
                    ok=False,
                )
        old, new = editions
        changes = _changes(_words(old), _words(new))
        text = _comparison(f"section {asked.section} of the {law}", years, changes)
        return ToolResult(text, [_worked_out("Comparison", text)])

    def deadline(self, asked: CalculateDeadline) -> ToolResult:
        """Count days. No model does arithmetic."""
        last = calculate_deadline(asked.issue_date, asked.days)
        left = days_left(last, today=self.today) or 0
        when = f"{left} days from today" if left >= 0 else f"{-left} days ago"
        text = (
            f"{asked.days} days from {asked.issue_date:%d %B %Y} end on {last:%d %B %Y}, "
            f"which is {when} ({self.today:%d %B %Y})."
        )
        return ToolResult(text, [_worked_out("Deadline", text)])


def _worked_out(title: str, text: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=uuid.uuid7(),
        document_id=NO_DOCUMENT,
        document_title=title,
        hierarchy={},
        text=text,
        page_start=0,
        page_end=0,
        score=1.0,
    )


def _headings(sources: list[RetrievedChunk]) -> str:
    """The place of each passage and its first words, so the model can plan without reading all."""
    shown = []
    for source in sources:
        place, _, body = source.text.partition("\n")
        shown.append(f"[{place}] {' '.join(body.split())[:_PEEK_CHARS]}")
    return " | ".join(shown)


def _words(parts: list[RetrievedChunk]) -> list[str]:
    """The words of a section without its headings and the numbers of its footnotes."""
    text = " ".join(part.text.partition("\n")[2] for part in parts)
    return _BRACKET.sub("", _FOOTNOTE.sub("", text)).split()


def _changes(old: list[str], new: list[str]) -> list[tuple[str, str]]:
    """Each changed place in both editions, with a few words around it."""
    keys = [[re.sub(r"[^\w%.]", "", word).casefold().strip(".") for word in w] for w in (old, new)]
    matcher = SequenceMatcher(None, keys[0], keys[1], autojunk=False)
    places: list[list[int]] = []
    for kind, a, b, c, d in matcher.get_opcodes():
        if kind == "equal" or not any(keys[0][a:b] + keys[1][c:d]):
            continue
        if places and a - places[-1][1] <= _CONTEXT:
            places[-1][1], places[-1][3] = b, d
        else:
            places.append([a, b, c, d])
    return [(_around(old, a, b), _around(new, c, d)) for a, b, c, d in places]


def _around(words: list[str], start: int, end: int) -> str:
    text = " ".join(words[max(0, start - _CONTEXT) : end + _CONTEXT])
    return text if len(text) <= _CHANGE_CHARS else f"{text[:_CHANGE_CHARS]}..."


def _comparison(name: str, years: list[int], changes: list[tuple[str, str]]) -> str:
    if not changes:
        return f"The text of {name} is the same in tax years {years[0]} and {years[1]}."
    lines = [f"Changes in {name} between tax years {years[0]} and {years[1]}."]
    for before, after in changes[:_MAX_CHANGES]:
        lines.append(f'In {years[0]}: "{before}" In {years[1]}: "{after}"')
    if len(changes) > _MAX_CHANGES:
        lines.append(f"{len(changes) - _MAX_CHANGES} more changes are not listed.")
    return "\n".join(lines)
