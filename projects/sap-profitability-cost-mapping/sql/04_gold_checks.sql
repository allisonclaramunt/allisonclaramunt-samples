-- Read-only checks on the Gold fact through the lakehouse SQL endpoint. Run them before and after a fix.
-- At real volume the row-by-row work stays in the endpoint and only these small results come back;
-- nb_reconcile_snapshots does the same comparison on full rows for a small table.

-- 1. Totals per SAP source system, fiscal year and currency type (compare before vs after).
--    Only calculated columns, so the query does not depend on the long names of the SAP fields.
SELECT source_system,
       fiscal_year,
       currency_type_PALEDGER                AS currency_type,
       COUNT_BIG(*)                          AS row_count,
       CAST(SUM(ex_factory_sales)       AS decimal(19, 2)) AS ex_factory_sales,
       CAST(SUM(material_costs)         AS decimal(19, 2)) AS material_costs,
       CAST(SUM(raw_material_costs)     AS decimal(19, 2)) AS raw_material_costs,
       CAST(SUM(production_costs)       AS decimal(19, 2)) AS production_costs,
       CAST(SUM(fixed_production_costs) AS decimal(19, 2)) AS fixed_production_costs,
       CAST(SUM(material_margin)        AS decimal(19, 2)) AS material_margin,
       CAST(SUM(net_contribution)       AS decimal(19, 2)) AS net_contribution,
       CAST(SUM(gross_margin)           AS decimal(19, 2)) AS gross_margin
FROM   gold.fact_profitability
GROUP  BY source_system, fiscal_year, currency_type_PALEDGER
ORDER  BY source_system, fiscal_year, currency_type_PALEDGER;

-- 2. The schema (compare before vs after: same names, types and order).
SELECT ORDINAL_POSITION, COLUMN_NAME, DATA_TYPE
FROM   INFORMATION_SCHEMA.COLUMNS
WHERE  TABLE_SCHEMA = 'gold' AND TABLE_NAME = 'fact_profitability'
ORDER  BY ORDINAL_POSITION;

-- 3. Formulas on every row (after): every count must be 0.
--    The SYS_B field list repeats meta.kpi_field with the Silver names of meta.column_map;
--    if the names differ in an environment, read meta.v_kpi_field_coverage first and adjust.
SELECT source_system,
       COUNT_BIG(*)                                                          AS row_count,
       SUM(CASE WHEN material_costs IS NULL THEN 1 ELSE 0 END)              AS material_empty,
       SUM(CASE WHEN source_system = 'SYS_B' AND ABS(material_costs + (
                 COALESCE(raw_material_other_VV210, 0) + COALESCE(not_set_VV211, 0) + COALESCE(not_set_VV212, 0)
               + COALESCE(not_set_VV213, 0) + COALESCE(not_set_VV214, 0) + COALESCE(packaging_material_VV215, 0)
               + COALESCE(not_set_VV216, 0) + COALESCE(not_set_VV217, 0) + COALESCE(not_set_VV218, 0)
               + COALESCE(not_set_VV219, 0) + COALESCE(material_semi_finished_VV220, 0))) > 0.005
                THEN 1 ELSE 0 END)                                           AS material_off,
       SUM(CASE WHEN ABS(material_margin - (ex_factory_sales + material_costs)) > 0.005 THEN 1 ELSE 0 END)   AS material_margin_off,
       SUM(CASE WHEN ABS(net_contribution - (material_margin + production_costs)) > 0.005 THEN 1 ELSE 0 END) AS net_contribution_off,
       SUM(CASE WHEN ABS(gross_margin - (net_contribution + fixed_production_costs)) > 0.005 THEN 1 ELSE 0 END) AS gross_margin_off,
       SUM(CASE WHEN ABS(raw_material_costs) > ABS(material_costs) + 0.005 THEN 1 ELSE 0 END)               AS raw_above_material
FROM   gold.fact_profitability
GROUP  BY source_system;
