"""Tenants, users, refresh tokens, audit log, RLS and the login lookup function.

Revision ID: 0001
Revises:
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from kaghaz.db.rls import CURRENT_TENANT_FN, drop_tenant_rls_sql, tenant_rls_sql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TS = sa.DateTime(timezone=True)

_AUTH_LOOKUP_FN = """
CREATE FUNCTION kaghaz_auth_user_by_email(p_email text)
RETURNS TABLE (id uuid, tenant_id uuid, role text, password_hash text, is_active boolean)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
    SELECT u.id, u.tenant_id, u.role::text, u.password_hash::text, u.is_active
    FROM public.users AS u
    WHERE u.email = lower(p_email)
$$;
"""


def upgrade() -> None:
    op.execute(CURRENT_TENANT_FN)

    op.create_table(
        "tenants",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("created_at", _TS, server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("email", sa.String(320), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", _TS, server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("role IN ('admin', 'consultant', 'viewer')", name="role_valid"),
        sa.CheckConstraint("email = lower(email)", name="email_lowercase"),
    )
    op.create_index("ix_users_tenant_id", "users", ["tenant_id"])
    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(32), nullable=False, unique=True),
        sa.Column("expires_at", _TS, nullable=False),
        sa.Column("rotated_at", _TS),
        sa.Column("revoked_at", _TS),
        sa.Column("created_at", _TS, server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
    op.create_index("ix_refresh_tokens_family_id", "refresh_tokens", ["family_id"])
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("target", sa.String(200)),
        sa.Column("created_at", _TS, server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_audit_log_tenant_id", "audit_log", ["tenant_id"])

    # Row-level security (STANDARDS.md section 5)
    for stmt in [
        *tenant_rls_sql("tenants", column="id"),
        *tenant_rls_sql("users"),
        *tenant_rls_sql("audit_log"),
    ]:
        op.execute(stmt)

    # Least-privilege grants for the runtime role. audit_log is append-only.
    op.execute("GRANT SELECT, INSERT, UPDATE ON tenants, users, refresh_tokens TO kaghaz_app")
    op.execute("GRANT SELECT, INSERT ON audit_log TO kaghaz_app")

    # Login lookup by email must work before a tenant is known: a narrow SECURITY DEFINER
    # function owned by kaghaz_auth (BYPASSRLS, NOLOGIN), executable only by kaghaz_app.
    op.execute(_AUTH_LOOKUP_FN)
    op.execute(
        "GRANT SELECT (id, tenant_id, email, role, password_hash, is_active) "
        "ON users TO kaghaz_auth"
    )
    op.execute("ALTER FUNCTION kaghaz_auth_user_by_email(text) OWNER TO kaghaz_auth")
    op.execute("REVOKE ALL ON FUNCTION kaghaz_auth_user_by_email(text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION kaghaz_auth_user_by_email(text) TO kaghaz_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS kaghaz_auth_user_by_email(text)")
    op.execute("REVOKE ALL ON users FROM kaghaz_auth")
    for table in ("audit_log", "users", "tenants"):
        for stmt in drop_tenant_rls_sql(table):
            op.execute(stmt)
    op.drop_table("audit_log")
    op.drop_table("refresh_tokens")
    op.drop_table("users")
    op.drop_table("tenants")
    op.execute("DROP FUNCTION IF EXISTS kaghaz_current_tenant()")
