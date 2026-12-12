"""Tenant isolation glue: the single place that sets `app.tenant_id`.

How it works:
- A session carries its tenant in `session.info["tenant_id"]`.
- Every time the session begins a transaction, an `after_begin` hook runs
  `set_config('app.tenant_id', <tenant>, true)` (transaction-local, so pooled connections never
  leak a tenant). Services may therefore commit freely; the next transaction is scoped again.
- No tenant in the session -> empty setting -> RLS policies match no tenant rows (fail closed).

The SQL builders below are used by Alembic migrations so every tenant table gets the same policies.
"""

from uuid import UUID

from sqlalchemy import event, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session, SessionTransaction

_TENANT_KEY = "tenant_id"
_SET_TENANT = text("SELECT set_config('app.tenant_id', :tenant_id, true)")
_installed = False


def _tenant_param(session: Session) -> str:
    tenant = session.info.get(_TENANT_KEY)
    return str(tenant) if tenant is not None else ""


def _after_begin(
    session: Session, _transaction: SessionTransaction, connection: Connection
) -> None:
    connection.execute(_SET_TENANT, {"tenant_id": _tenant_param(session)})


def install() -> None:
    """Register the after_begin hook once per process (idempotent)."""
    global _installed  # noqa: PLW0603  # reason: one-time process-wide registration
    if not _installed:
        event.listen(Session, "after_begin", _after_begin)
        _installed = True


def bind_tenant(session: AsyncSession, tenant_id: UUID | None) -> None:
    """Scope a session (not yet in a transaction) to a tenant."""
    session.info[_TENANT_KEY] = tenant_id


async def switch_tenant(session: AsyncSession, tenant_id: UUID) -> None:
    """Scope a session to a tenant, including the transaction already in progress.

    Used by flows that discover the tenant mid-request (login, registration).
    """
    session.info[_TENANT_KEY] = tenant_id
    if session.in_transaction():
        await session.execute(_SET_TENANT, {"tenant_id": str(tenant_id)})


# ----------------------------------------------------------------- migration SQL builders

CURRENT_TENANT_FN = """
CREATE OR REPLACE FUNCTION kaghaz_current_tenant() RETURNS uuid
LANGUAGE sql STABLE PARALLEL SAFE
AS $$ SELECT NULLIF(current_setting('app.tenant_id', true), '')::uuid $$;
"""


def tenant_rls_sql(
    table: str, *, column: str = "tenant_id", public_read: bool = False
) -> list[str]:
    """Statements that enable + force RLS and add tenant policies for one table.

    Args:
        table: Table name (trusted identifier from migration code, never user input).
        column: Column holding the tenant id (``id`` for the tenants table itself).
        public_read: Also allow reading rows whose tenant is NULL (shared public corpus).
            Writes of NULL-tenant rows are never allowed through these policies.

    Returns:
        SQL statements to execute in order.
    """
    own = f"{column} = kaghaz_current_tenant()"
    read = f"({own} OR {column} IS NULL)" if public_read else own
    return [
        f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY",
        f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY",
        f"CREATE POLICY {table}_select ON {table} FOR SELECT USING ({read})",
        f"CREATE POLICY {table}_insert ON {table} FOR INSERT WITH CHECK ({own})",
        f"CREATE POLICY {table}_update ON {table} FOR UPDATE USING ({own}) WITH CHECK ({own})",
        f"CREATE POLICY {table}_delete ON {table} FOR DELETE USING ({own})",
    ]


def drop_tenant_rls_sql(table: str) -> list[str]:
    """Inverse of :func:`tenant_rls_sql` for downgrades."""
    stmts: list[str] = [
        f"DROP POLICY IF EXISTS {table}_{op} ON {table}"
        for op in ("select", "insert", "update", "delete")
    ]
    stmts.append(f"DROP POLICY IF EXISTS {table}_public_ingest ON {table}")
    stmts.append(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    return stmts


def ingest_role_rls_sql(
    table: str, *, column: str = "tenant_id", role: str = "kaghaz_ingest"
) -> str:
    """Policy letting the corpus-ingest role read and write only public (NULL-tenant) rows.

    Permissive policies are OR-ed per role, so this adds public-row access for that role alone.
    """
    return (
        f"CREATE POLICY {table}_public_ingest ON {table} FOR ALL TO {role} "
        f"USING ({column} IS NULL) WITH CHECK ({column} IS NULL)"
    )
