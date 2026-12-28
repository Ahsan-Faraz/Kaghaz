"""HTTP routes for the agent. Runs are streamed as server-sent events.

Events: ``started`` (the run id), ``step`` (one per tool call), then ``run`` (the whole run) or
``error``. If the connection is lost the run stops and can be continued later.
"""

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from kaghaz.core.errors import KaghazError
from kaghaz.core.pagination import MAX_PAGE_SIZE, Page
from kaghaz.core.principal import Principal
from kaghaz.http.deps import (
    ModelsDep,
    RateLimiterDep,
    ResourcesDep,
    SettingsDep,
    TenantSession,
    TenantSessionsDep,
    require,
)
from kaghaz.modules.agent import service
from kaghaz.modules.agent.schemas import ApprovalCreate, RunCreate, RunRead, RunSummary, StepRead
from kaghaz.modules.agent.service import Office
from kaghaz.security.permissions import Permission

log = structlog.get_logger(__name__)
router = APIRouter(prefix="/agent/runs", tags=["agent"])
Runner = Annotated[Principal, Depends(require(Permission.AGENT_RUN))]


class _Started(BaseModel):
    id: UUID


class _Failed(BaseModel):
    code: str
    detail: str


def get_office(
    principal: Runner,
    models: ModelsDep,
    resources: ResourcesDep,
    sessions: TenantSessionsDep,
    settings: SettingsDep,
) -> Office:
    """Everything a run needs."""
    return Office(sessions, principal, models, resources.answering, settings, resources.trace_sink)


_running: set[asyncio.Task[RunRead]] = set()
OfficeDep = Annotated[Office, Depends(get_office)]
_STREAM = {
    200: {"content": {"text/event-stream": {}}, "description": "started, step..., run or error"},
    404: {"description": "No such run or notice"},
    409: {"description": "The run or the notice is not in the right state"},
    429: {"description": "Too many requests"},
    503: {"description": "Model is down"},
}


@router.post(
    "",
    response_class=StreamingResponse,
    status_code=status.HTTP_200_OK,
    summary="Give the agent a question",
    responses=_STREAM,  # type: ignore[arg-type]
)
async def start_run(
    body: RunCreate, office: OfficeDep, session: TenantSession, limiter: RateLimiterDep
) -> StreamingResponse:
    """The agent reads the law or a notice step by step. It asks before it drafts a reply."""
    run_id = await service.start(session, office.principal, body, limiter=limiter)
    return _stream(office, run_id)


@router.post(
    "/{run_id}/approval",
    response_class=StreamingResponse,
    status_code=status.HTTP_200_OK,
    summary="Approve or decline the step a run waits for",
    responses=_STREAM,  # type: ignore[arg-type]
)
async def decide(
    run_id: UUID,
    body: ApprovalCreate,
    office: OfficeDep,
    session: TenantSession,
    limiter: RateLimiterDep,
) -> StreamingResponse:
    """The run goes on either way; a declined tool is not used."""
    await service.settle_approval(session, office.principal, run_id, body, limiter=limiter)
    return _stream(office, run_id, approved=body.approved)


@router.post(
    "/{run_id}/continuation",
    response_class=StreamingResponse,
    status_code=status.HTTP_200_OK,
    summary="Continue a run that was interrupted",
    responses=_STREAM,  # type: ignore[arg-type]
)
async def continue_run(
    run_id: UUID, office: OfficeDep, session: TenantSession, limiter: RateLimiterDep
) -> StreamingResponse:
    """Goes on after the last finished step."""
    await service.take_interrupted(session, office.principal, run_id, limiter=limiter)
    return _stream(office, run_id)


@router.get("", response_model=Page[RunSummary], summary="List your runs")
async def list_runs(
    principal: Runner,
    session: TenantSession,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    cursor: UUID | None = None,
) -> Page[RunSummary]:
    """Newest first. Colleagues' runs are not in it."""
    return await service.list_runs(session, principal, limit=limit, cursor=cursor)


@router.get(
    "/{run_id}",
    response_model=RunRead,
    summary="Look at one of your runs",
    responses={404: {"description": "No such run"}},
)
async def get_run(
    run_id: UUID, principal: Runner, session: TenantSession, settings: SettingsDep
) -> RunRead:
    """Its steps so far, and the answer once it is done."""
    return await service.get_run(session, principal, settings, run_id)


def _stream(office: Office, run_id: UUID, *, approved: bool | None = None) -> StreamingResponse:
    return StreamingResponse(
        _events(office, run_id, approved=approved),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no"},
    )


async def _events(office: Office, run_id: UUID, *, approved: bool | None) -> AsyncIterator[str]:
    """Run in a task of its own, so that leaving stops the work and still saves its state."""
    steps: asyncio.Queue[StepRead | None] = asyncio.Queue()

    async def work() -> RunRead:
        try:
            return await service.work(office, run_id, on_step=steps.put, approved=approved)
        finally:
            steps.put_nowait(None)

    yield _event("started", _Started(id=run_id))
    working = asyncio.create_task(work())
    _running.add(working)  # the loop itself would let it be garbage collected
    working.add_done_callback(_running.discard)
    try:
        while (done := await steps.get()) is not None:
            yield _event("step", done)
        yield _event("run", await working)
    except KaghazError as error:
        yield _event("error", _Failed(code=error.code, detail=error.detail))
    except Exception as error:  # noqa: BLE001  # reason: the response has begun, so no handler can answer
        log.error("agent_run_failed", run_id=str(run_id), error_type=type(error).__name__)  # noqa: TRY400
        yield _event("error", _Failed(code="internal_error", detail="Something went wrong."))
    finally:
        working.cancel()


def _event(name: str, data: BaseModel) -> str:
    return f"event: {name}\ndata: {data.model_dump_json()}\n\n"
