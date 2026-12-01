-- lh_bronze SQL analytics endpoint: the only door for people to the multi-tenant Graph rows.
--
-- dbo.graph_users   Delta table written by nb_ingest_graph, every tenant in one table, tenant_id on every row.
-- dbo.tenant_access Delta table kept by the platform team: one row per (user_principal, tenant_id) grant.
--                   Columns: user_principal VARCHAR, tenant_id VARCHAR, granted_at DATETIME2.
--
-- The view returns a row only when the caller has a grant for that row's tenant. Readers get SELECT on the
-- view and nothing on the tables, so there is no way around it. graph-ingestion/tenant_scope.py applies the
-- same rule for reads from Python.

CREATE VIEW dbo.v_graph_users
AS
SELECT
    u.tenant_id,
    u.id,
    u.displayName,
    u.mailNickname,
    u.jobTitle,
    u.department,
    u.accountEnabled,
    u.onPremisesExtensionAttributes_extensionAttribute1 AS plant_code,
    u._page_no
FROM dbo.graph_users AS u
WHERE EXISTS (
    SELECT 1
    FROM dbo.tenant_access AS a
    WHERE a.tenant_id = u.tenant_id
      AND a.user_principal = SUSER_SNAME()
);
GO

-- Readers: an Entra group (placeholder name). Bound to the view only.
GRANT SELECT ON dbo.v_graph_users TO [grp-graph-readers];
DENY SELECT ON dbo.graph_users TO [grp-graph-readers];
DENY SELECT ON dbo.tenant_access TO [grp-graph-readers];
GO
