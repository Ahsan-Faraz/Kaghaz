"""Cursor pagination primitives shared by list endpoints."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict

MAX_PAGE_SIZE = 100


class Page[T](BaseModel):
    """One page of results. Pass ``next_cursor`` back as ``?cursor=`` to continue."""

    model_config = ConfigDict(frozen=True)

    items: list[T]
    next_cursor: UUID | None
