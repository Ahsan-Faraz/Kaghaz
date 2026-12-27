"""The agent's tools for the one notice of its run."""

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.agent.tools import ToolResult
from kaghaz.core.config import Settings
from kaghaz.core.principal import Principal
from kaghaz.modules.notices import service as notices
from kaghaz.modules.notices.schemas import NoticeContent
from kaghaz.rag.schemas import LineBox, RetrievedChunk


@dataclass(frozen=True, slots=True)
class TenantNotice:
    """Implements ``kaghaz.agent.tools.NoticeTools``."""

    open_session: Callable[[], AbstractAsyncContextManager[AsyncSession]]
    principal: Principal
    settings: Settings
    notice_id: UUID

    async def extract_notice(self) -> ToolResult:
        """The masked fields and explanation that were stored when the notice was read."""
        async with self.open_session() as session:
            content = await notices.get_masked(session, self.notice_id)
        text = describe_notice(content)
        fields = content.fields
        own = next((s for s in content.sources if s.is_notice), None)
        source = RetrievedChunk(
            chunk_id=self.notice_id,
            document_id=own.document_id if own else self.notice_id,
            document_title="Notice",
            hierarchy={},
            text=text,
            page_start=own.page if own else 1,
            page_end=own.page if own else 1,
            score=1.0,
            line_boxes=tuple(LineBox(b.page, b.bbox) for b in own.line_boxes) if own else (),
        )
        # The powers of the office come from the law on the day it wrote; that edition comes first.
        years = [content.law_tax_year, *([fields.tax_year] if fields.tax_year else [])]
        return ToolResult(text, [source], years=years)

    async def draft_reply(self) -> ToolResult:
        """Record that a draft was made. Its text goes to the user, never to the model."""
        async with self.open_session() as session:
            await notices.create_draft(session, self.principal, self.settings, self.notice_id)
        return ToolResult("A draft reply is ready. The user sees it next to the answer.")


def describe_notice(content: NoticeContent) -> str:
    """The reading as short lines the model can quote."""
    fields = content.fields
    counted = " (counted from the date of the notice)" if fields.deadline_counted else ""
    rows = [
        ("Type", fields.notice_type.value.replace("_", " ")),
        ("Law", fields.law),
        ("Office", fields.issuing_office),
        ("Sections named", ", ".join(fields.section_invoked)),
        ("Tax year the notice is about", fields.tax_year),
        ("Date of the notice", fields.issue_date and f"{fields.issue_date:%d %B %Y}"),
        ("Deadline", fields.deadline and f"{fields.deadline:%d %B %Y}{counted}"),
        (
            "Amount demanded",
            fields.amount_demanded_pkr is not None and f"Rs {fields.amount_demanded_pkr:,.0f}",
        ),
        ("Required", "; ".join(fields.required_actions)),
        ("Documents requested", "; ".join(fields.documents_requested)),
    ]
    lines = [f"{label}: {value}" if value else f"{label}: not stated" for label, value in rows]
    return "Reading of the user's notice\n" + "\n".join(lines)
