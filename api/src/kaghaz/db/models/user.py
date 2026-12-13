"""User model."""

import uuid

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from kaghaz.core.enums import Role
from kaghaz.db.base import Base, CreatedAt, UUIDPrimaryKey

_ROLE_VALUES = ", ".join(f"'{r.value}'" for r in Role)


class User(UUIDPrimaryKey, CreatedAt, Base):
    """A person belonging to exactly one tenant. Emails are globally unique and stored lowercase."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(f"role IN ({_ROLE_VALUES})", name="role_valid"),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), index=True
    )
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
