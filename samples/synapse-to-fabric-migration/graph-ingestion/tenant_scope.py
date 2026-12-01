"""Tenant-scoped reads of the multi-tenant Bronze tables: a query can only ever return one allowed tenant.

Bronze holds every tenant in one table (graph_users, with a tenant_id column). Readers never query it
directly; they go through one of two doors, which apply the same rule:
- SQL: the view dbo.v_graph_users (sql/02_v_graph_users_scoped.sql) filters on the caller's grants in
  dbo.tenant_access;
- Python (a notebook or a service): this module. It builds a parameterized query for ONE tenant and refuses
  a tenant the caller has no grant for, before anything reaches the database.

Example:
    allowed = tenants_for_user(access_rows, "analyst.one")          # {"contoso"}
    sql, params = scoped_query("dbo.graph_users", ["id", "displayName"], "contoso", allowed)
    # "SELECT tenant_id, id, displayName FROM dbo.graph_users WHERE tenant_id = ?", ["contoso"]
    scoped_query("dbo.graph_users", ["id"], "fabrikam", allowed)    # raises CrossTenantError
"""

import re

IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class CrossTenantError(PermissionError):
    """A read asked for a tenant the caller has no grant for."""


def tenants_for_user(access_rows, user):
    """Tenant codes granted to a user. access_rows: [{"user_principal", "tenant_id"}], as in dbo.tenant_access."""
    return set(row["tenant_id"] for row in access_rows if row["user_principal"].lower() == user.lower())


def check_tenant_allowed(tenant_id, allowed_tenants):
    """Raise CrossTenantError unless exactly one granted tenant is asked for."""
    if not isinstance(tenant_id, str) or not tenant_id:
        raise CrossTenantError("a scoped read needs exactly one tenant code, got %r" % (tenant_id,))
    if tenant_id not in allowed_tenants:
        raise CrossTenantError("no grant for tenant %r (granted: %s)" % (tenant_id, sorted(allowed_tenants) or "none"))


def check_identifier(name):
    """Table and column names are plain identifiers (schema.table allowed), so they cannot carry SQL."""
    parts = name.split(".")
    if len(parts) > 3 or not all(IDENTIFIER.match(part) for part in parts):
        raise ValueError("not a plain identifier: %r" % name)
    return name


def scoped_query(table, columns, tenant_id, allowed_tenants):
    """(sql, params) reading one tenant only. The tenant is a parameter, never pasted into the text."""
    check_tenant_allowed(tenant_id, allowed_tenants)
    check_identifier(table)
    selected = ["tenant_id"] + [check_identifier(c) for c in columns if c != "tenant_id"]
    sql = "SELECT %s FROM %s WHERE tenant_id = ?" % (", ".join(selected), table)
    return sql, [tenant_id]


def scoped_rows(rows, tenant_id, allowed_tenants):
    """The rows of one granted tenant, for data already in memory (e.g. a DataFrame collected to rows)."""
    check_tenant_allowed(tenant_id, allowed_tenants)
    return [row for row in rows if row.get("tenant_id") == tenant_id]
