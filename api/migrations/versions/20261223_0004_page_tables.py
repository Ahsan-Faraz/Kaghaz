"""Tables per page, with merged cells resolved (RLS and grants of ``pages`` already apply).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("pages", sa.Column("tables", JSONB(), server_default="[]", nullable=False))


def downgrade() -> None:
    op.drop_column("pages", "tables")
