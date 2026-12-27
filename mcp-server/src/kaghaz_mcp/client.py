"""Typed HTTP client for the Kaghaz API (the MCP server never touches the database)."""

from typing import Any, Literal
from uuid import UUID

import httpx
from pydantic import BaseModel, ConfigDict

from kaghaz_mcp.config import McpSettings

type LawName = Literal["income_tax", "sales_tax", "federal_excise", "customs"]

_PROBLEMS = {
    401: "Kaghaz does not accept the API key. It may have expired or been revoked: make a new one.",
    403: "This API key may not read notices. An admin can make a key that may.",
    404: "Kaghaz has no such notice.",
    409: "Kaghaz has not finished reading this notice, or could not read it.",
    422: "Kaghaz does not accept these values.",
    429: "Too many requests. Wait a few minutes.",
    503: "Kaghaz is busy or its search is switched off. Try again in a minute.",
}


class KaghazApiError(Exception):
    """A failure to explain to the user. The message holds no internals and no key."""


class _Read(BaseModel):
    model_config = ConfigDict(frozen=True)  # new fields in the API are ignored, not an error


class Passage(_Read):
    """A passage of published law."""

    document_title: str
    text: str
    page_start: int
    page_end: int
    later_amendments: list[str]


class CourtRuling(_Read):
    """A court struck down a provision the law book still prints."""

    text: str
    source_url: str
    page: int


class Law(_Read):
    """Passages in force for one tax year."""

    tax_year: int
    tax_year_assumed: bool
    passages: list[Passage]
    more: bool
    court_rulings: list[CourtRuling]
    disclaimer: str


class NoticeItem(_Read):
    """A notice in the list."""

    id: UUID
    status: str
    risk_level: str | None
    created_at: str


class Notices(_Read):
    """The newest notices."""

    items: list[NoticeItem]


class NoticeFields(_Read):
    """What the notice says, checked against its text by Kaghaz."""

    notice_type: str
    law: str
    issuing_office: str | None
    section_invoked: list[str]
    tax_year: int | None
    issue_date: str | None
    deadline: str | None
    deadline_counted: bool
    amount_demanded_pkr: str | None
    required_actions: list[str]
    documents_requested: list[str]
    not_confirmed: list[str]


class Notice(_Read):
    """A read notice with placeholders instead of personal details."""

    fields: NoticeFields
    explanation: list[str]
    days_left: int | None
    today: str
    law_tax_year: int
    truncated: bool
    court_rulings: list[CourtRuling]
    disclaimer: str


class KaghazClient:
    """Calls the lookup endpoints. They only read."""

    def __init__(
        self, settings: McpSettings, *, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        """Open a connection pool. ``transport`` replaces the network in tests."""
        self._http = httpx.AsyncClient(
            base_url=f"{str(settings.api_base_url).rstrip('/')}/api/v1/lookup",
            headers={"Authorization": f"Bearer {settings.api_key.get_secret_value()}"},
            timeout=settings.timeout_seconds,
            transport=transport,
        )

    async def aclose(self) -> None:
        """Close the connections."""
        await self._http.aclose()

    async def search_law(self, query: str, tax_year: int | None) -> Law:
        """Search published law."""
        body = {"query": query, "tax_year": tax_year}
        return Law.model_validate(await self._call("POST", "/law-searches", json=body))

    async def get_section(self, law: LawName, section: str, tax_year: int | None) -> Law:
        """Read one section. ``section`` must already be checked: it becomes part of the address."""
        params = {"tax_year": tax_year} if tax_year else {}
        path = f"/laws/{law}/sections/{section}"
        return Law.model_validate(await self._call("GET", path, params=params))

    async def list_notices(self) -> Notices:
        """The newest notices."""
        return Notices.model_validate(await self._call("GET", "/notices"))

    async def explain_notice(self, notice_id: UUID) -> Notice:
        """One notice."""
        return Notice.model_validate(await self._call("GET", f"/notices/{notice_id}"))

    async def _call(self, method: str, path: str, **kwargs: Any) -> object:  # noqa: ANN401  # reason: httpx arguments
        try:
            response = await self._http.request(method, path, **kwargs)
        except httpx.TimeoutException as error:
            raise KaghazApiError("Kaghaz took too long. Try again in a minute.") from error
        except httpx.TransportError as error:
            raise KaghazApiError("Kaghaz is not running. Start it, then try again.") from error
        if response.is_success:
            return response.json()
        raise KaghazApiError(_PROBLEMS.get(response.status_code, "Kaghaz had a problem."))
