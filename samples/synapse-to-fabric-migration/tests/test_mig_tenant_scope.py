"""tenant_scope.py and the scoped view: a read returns one granted tenant, and a cross-tenant read is refused."""

import pytest

from mig_paths import SAMPLE  # also puts graph-ingestion/ on sys.path

import tenant_scope as ts  # noqa: E402

ACCESS = [
    {"user_principal": "analyst.one", "tenant_id": "contoso"},
    {"user_principal": "analyst.two", "tenant_id": "contoso"},
    {"user_principal": "analyst.two", "tenant_id": "fabrikam"},
]
ROWS = [
    {"tenant_id": "contoso", "id": "c1"},
    {"tenant_id": "fabrikam", "id": "f1"},
    {"tenant_id": "contoso", "id": "c2"},
]


def test_grants_per_user():
    assert ts.tenants_for_user(ACCESS, "analyst.one") == {"contoso"}
    assert ts.tenants_for_user(ACCESS, "Analyst.Two") == {"contoso", "fabrikam"}
    assert ts.tenants_for_user(ACCESS, "someone.else") == set()


def test_scoped_query_reads_one_tenant_through_a_parameter():
    sql, params = ts.scoped_query("dbo.graph_users", ["id", "displayName"], "contoso", {"contoso"})
    assert sql == "SELECT tenant_id, id, displayName FROM dbo.graph_users WHERE tenant_id = ?"
    assert params == ["contoso"]
    assert "contoso" not in sql  # the tenant never becomes part of the SQL text


def test_cross_tenant_query_is_refused():
    allowed = ts.tenants_for_user(ACCESS, "analyst.one")
    with pytest.raises(ts.CrossTenantError, match="no grant for tenant 'fabrikam'"):
        ts.scoped_query("dbo.graph_users", ["id"], "fabrikam", allowed)


@pytest.mark.parametrize("tenant", [None, "", ["contoso", "fabrikam"], ("contoso",)])
def test_a_read_needs_exactly_one_tenant(tenant):
    with pytest.raises(ts.CrossTenantError):
        ts.scoped_query("dbo.graph_users", ["id"], tenant, {"contoso", "fabrikam"})


def test_a_user_without_grants_reads_nothing():
    with pytest.raises(ts.CrossTenantError, match="granted: none"):
        ts.scoped_rows(ROWS, "contoso", ts.tenants_for_user(ACCESS, "someone.else"))


@pytest.mark.parametrize("table, columns", [
    ("dbo.graph_users; DROP TABLE x", ["id"]),
    ("dbo.graph_users", ["id FROM dbo.graph_users --"]),
    ("a.b.c.d", ["id"]),
])
def test_identifiers_cannot_carry_sql(table, columns):
    with pytest.raises(ValueError):
        ts.scoped_query(table, columns, "contoso", {"contoso"})


def test_scoped_rows_keep_only_the_asked_tenant():
    assert [r["id"] for r in ts.scoped_rows(ROWS, "contoso", {"contoso"})] == ["c1", "c2"]
    with pytest.raises(ts.CrossTenantError):
        ts.scoped_rows(ROWS, "fabrikam", {"contoso"})


def test_sql_view_filters_on_the_caller_and_closes_the_tables():
    sql = (SAMPLE / "graph-ingestion" / "sql" / "02_v_graph_users_scoped.sql").read_text(encoding="utf-8")
    assert "a.tenant_id = u.tenant_id" in sql and "a.user_principal = SUSER_SNAME()" in sql
    assert "GRANT SELECT ON dbo.v_graph_users" in sql
    assert "DENY SELECT ON dbo.graph_users" in sql and "DENY SELECT ON dbo.tenant_access" in sql
