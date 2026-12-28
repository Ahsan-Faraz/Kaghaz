"""A finished run as it may be kept: masked, and without the text of the notice."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.agent.state import load_sources
from kaghaz.core.enums import ToolOutcome
from kaghaz.core.errors import ConflictError, NotFoundError
from kaghaz.core.principal import Principal
from kaghaz.modules.agent import repository
from kaghaz.modules.agent.schemas import StepTaken, StoredResult
from kaghaz.modules.agent.service import source_kind
from kaghaz.modules.chat.recent import RecentAnswer, SeenPassage
from kaghaz.privacy.pii import mask_identifiers


@dataclass(frozen=True, slots=True)
class FinishedRun:
    """What a report about a run needs."""

    answer: RecentAnswer
    steps: list[StepTaken]
    notice_id: UUID | None


async def get_finished(session: AsyncSession, principal: Principal, run_id: UUID) -> FinishedRun:
    """The user's own finished run, with placeholders for personal details.

    Raises:
        NotFoundError: This user has no such run.
        ConflictError: The run has no answer yet.
    """
    run = await repository.get(session, run_id, user_id=principal.user_id)
    if run is None:
        raise NotFoundError
    if run.result is None:
        raise ConflictError("This task has no answer yet.")
    result = StoredResult.model_validate(run.result)
    cited = {n for claim in result.claims for n in claim["citations"]}
    kinds = [(n, s, source_kind(s, run)) for n, s in enumerate(load_sources(result.sources), 1)]
    return FinishedRun(
        RecentAnswer(
            question=run.question,
            answer=mask_identifiers("\n".join(claim["text"] for claim in result.claims)),
            language=result.language,
            tax_year=result.tax_year,
            refusal=result.refusal,
            passages=[
                SeenPassage(
                    chunk_id=s.chunk_id,
                    document_id=s.document_id if kind == "law" else None,
                    document_title=s.document_title,
                    page=s.page_start if kind == "law" else None,
                    text=s.text,
                    cited=n in cited,
                )
                for n, s, kind in kinds
                if kind != "notice"  # it stays in the notice, behind its own access check
            ],
        ),
        [
            StepTaken.model_validate(
                {"tool": c.tool, "arguments": c.args, "outcome": ToolOutcome(c.outcome)}
            )
            for c in await repository.tool_calls(session, run_id)
        ],
        run.notice_id,
    )
