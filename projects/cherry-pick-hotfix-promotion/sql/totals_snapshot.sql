-- Totals of the Gold profitability fact, one row per SAP source system, fiscal year and currency type.
--
-- Run on the SQL analytics endpoint of lh_gold before the hotfix release and after the first data run
-- with the fix; checks/compare_before_after.py compares the two CSV files.
-- Read-only. The column names are the ones checks/compare_rules.yml expects.

SELECT
    source_system,
    CAST(fiscal_year AS varchar(4))                 AS fiscal_year,
    currency_type,
    COUNT_BIG(*)                                    AS row_count,
    CAST(SUM(net_sales) AS decimal(19, 2))          AS net_sales,
    CAST(SUM(raw_material_cost) AS decimal(19, 2))  AS raw_material_cost,
    CAST(SUM(material_cost) AS decimal(19, 2))      AS material_cost,
    CAST(SUM(material_margin) AS decimal(19, 2))    AS material_margin
FROM dbo.fact_profitability
GROUP BY source_system, fiscal_year, currency_type
ORDER BY source_system, fiscal_year, currency_type;
