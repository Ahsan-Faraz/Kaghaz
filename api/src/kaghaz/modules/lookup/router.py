"""Lookup routes for other programs. They take a tenant API key, never a user's token."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from kaghaz.agent.tools import LawName
from kaghaz.core.pagination import MAX_PAGE_SIZE, Page
from kaghaz.core.types import FIRST_TAX_YEAR, LAST_TAX_YEAR
from kaghaz.http.deps import KeyHolderDep, KeySession, ModelsDep, ResourcesDep, SettingsDep
from kaghaz.modules.lookup import service
from kaghaz.modules.lookup.schemas import LawRead, LawSearch, NoticeExplained, NoticeItem

router = APIRouter(
    prefix="/lookup",
    tags=["lookup"],
    responses={
        401: {"description": "Not a valid API key"},
        429: {"description": "Too many requests"},
    },
)


@router.post(
    "/law-searches",
    response_model=LawRead,
    summary="Search published law",
    responses={503: {"description": "Models are busy or off"}},
)
async def search_law(
    asked: LawSearch,
    session: KeySession,
    models: ModelsDep,
    resources: ResourcesDep,
    settings: SettingsDep,
) -> LawRead:
    """The law's own words, best first. No text is written by a model."""
    return await service.search_law(
        session, asked, models, turn=resources.answering, settings=settings
    )


@router.get("/laws/{law}/sections/{section}", response_model=LawRead, summary="Read a section")
async def get_section(
    law: LawName,
    section: str,
    session: KeySession,
    tax_year: Annotated[int | None, Query(ge=FIRST_TAX_YEAR, le=LAST_TAX_YEAR)] = None,
) -> LawRead:
    """No passages means the section is not stored for that year."""
    return await service.get_section(session, law, section, tax_year=tax_year)


@router.get(
    "/notices",
    response_model=Page[NoticeItem],
    summary="List notices",
    responses={403: {"description": "This key may not read notices"}},
)
async def list_notices(
    session: KeySession,
    holder: KeyHolderDep,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 20,
    cursor: UUID | None = None,
) -> Page[NoticeItem]:
    """Newest first."""
    return await service.list_notices(session, holder, limit=limit, cursor=cursor)


@router.get(
    "/notices/{notice_id}",
    response_model=NoticeExplained,
    summary="One notice, with personal details hidden",
    responses={
        403: {"description": "This key may not read notices"},
        404: {"description": "Not found"},
        409: {"description": "Not read yet"},
    },
)
async def explain_notice(
    notice_id: UUID, session: KeySession, holder: KeyHolderDep
) -> NoticeExplained:
    """Placeholders are never replaced here."""
    return await service.explain_notice(session, holder, notice_id)
