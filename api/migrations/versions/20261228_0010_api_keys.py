"""API keys that let another program look things up for a tenant.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from kaghaz.db.rls import drop_tenant_rls_sql, tenant_rls_sql

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# A key arrives before a tenant is known, like an email at login (revision 0001).
_LOOKUP_FN = """
CREATE FUNCTION kaghaz_auth_api_key(p_hash bytea)
RETURNS TABLE (id uuid, tenant_id uuid, reads_notices boolean)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
    SELECT k.id, k.tenant_id, k.reads_notices
    FROM public.api_keys AS k
    WHERE k.key_hash = p_hash AND k.revoked_at IS NULL AND k.expires_at > now()
$$;
"""


def _time(name: str, *, nullable: bool = False, **kwargs: object) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable, **kwargs)  # type: ignore[arg-type]


def upgrade() -> None:
    op.create_table(
        "api_keys",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), index=True
        ),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("key_hash", sa.LargeBinary(32), nullable=False, unique=True),
        sa.Column("reads_notices", sa.Boolean(), nullable=False),
        _time("created_at", server_default=sa.func.now()),
        _time("expires_at"),
        _time("last_used_at", nullable=True),
        _time("revoked_at", nullable=True),
        sa.CheckConstraint("octet_length(key_hash) = 32", name="key_is_hashed"),
    )
    for stmt in tenant_rls_sql("api_keys"):
        op.execute(stmt)
    op.execute("GRANT SELECT, INSERT ON api_keys TO kaghaz_app")
    op.execute("GRANT UPDATE (last_used_at, revoked_at) ON api_keys TO kaghaz_app")

    op.execute(_LOOKUP_FN)
    op.execute(
        "GRANT SELECT (id, tenant_id, key_hash, reads_notices, expires_at, revoked_at) "
        "ON api_keys TO kaghaz_auth"
    )
    op.execute("ALTER FUNCTION kaghaz_auth_api_key(bytea) OWNER TO kaghaz_auth")
    op.execute("REVOKE ALL ON FUNCTION kaghaz_auth_api_key(bytea) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION kaghaz_auth_api_key(bytea) TO kaghaz_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS kaghaz_auth_api_key(bytea)")
    for stmt in drop_tenant_rls_sql("api_keys"):
        op.execute(stmt)
    op.drop_table("api_keys")
