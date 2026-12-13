"""Tenant (organisation) model."""

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from kaghaz.db.base import Base, CreatedAt, UUIDPrimaryKey


class Tenant(UUIDPrimaryKey, CreatedAt, Base):
    """An organisation. RLS: a session sees only its own tenant row."""

    __tablename__ = "tenants"

    name: Mapped[str] = mapped_column(String(200))
