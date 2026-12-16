import pytest

from kaghaz.db.rls import tenant_rls_sql

pytestmark = [pytest.mark.unit, pytest.mark.security]


def test_policies_force_rls_and_never_allow_writing_public_rows() -> None:
    sql = tenant_rls_sql("chunks", public_read=True)
    writes = [s for s in sql if "FOR INSERT" in s or "FOR UPDATE" in s]

    assert "ALTER TABLE chunks FORCE ROW LEVEL SECURITY" in sql
    assert any("IS NULL" in s for s in sql if "FOR SELECT" in s)
    assert writes
    assert all("IS NULL" not in s for s in writes)


def test_private_tables_do_not_expose_public_rows() -> None:
    assert all("IS NULL" not in s for s in tenant_rls_sql("notices"))
