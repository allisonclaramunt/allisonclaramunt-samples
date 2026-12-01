-- Fabric Warehouse wh_sales: the daily load, rewritten from the dedicated-pool procedure.
-- What changed:
--   * customers come from lh_silver.dbo.kna1 (Delta, written by nb_clean_erp_table) instead of an external table;
--   * sales items come from lh_silver.dbo.sales_items (Delta, written by nb_build_sales_items) instead of a
--     staging table loaded by the Spark connector;
--   * the new customer keys are the current max + ROW_NUMBER, in customer_id order;
--   * the work table has no distribution option; the fact rows are replaced in one transaction;
--   * no materialized view to rebuild (dbo.v_customer_sales is a plain view);
--   * the log row counts the fact rows directly instead of reading the PDW request views.

CREATE PROCEDURE dbo.usp_load_fact_sales
    @run_date DATE
AS
BEGIN
    SET NOCOUNT ON;

    -- 1. New customers only, with the next free keys
    INSERT INTO dbo.dim_customer (customer_key, customer_id, customer_name, country_code, loaded_at)
    SELECT COALESCE(m.max_key, 0) + ROW_NUMBER() OVER (ORDER BY k.KUNNR),
           k.KUNNR, k.NAME1, k.LAND1, SYSUTCDATETIME()
    FROM lh_silver.dbo.kna1 AS k
    CROSS JOIN (SELECT MAX(customer_key) AS max_key FROM dbo.dim_customer) AS m
    WHERE NOT EXISTS (SELECT 1 FROM dbo.dim_customer AS d WHERE d.customer_id = k.KUNNR);

    -- 2. Latest version of each sales item, as a work table
    DROP TABLE IF EXISTS dbo.work_sales_items_latest;

    CREATE TABLE dbo.work_sales_items_latest
    AS
    SELECT order_id, item_no, customer_id, material_id, order_date, quantity, net_value, currency
    FROM (
        SELECT s.order_id, s.item_no, s.customer_id, s.material_id, s.order_date, s.quantity, s.net_value, s.currency,
               ROW_NUMBER() OVER (PARTITION BY s.order_id, s.item_no ORDER BY s.loaded_at DESC) AS version_no
        FROM lh_silver.dbo.sales_items AS s
    ) AS v
    WHERE v.version_no = 1;

    -- 3. Replace the fact rows in one transaction, so a reader never sees an empty table
    BEGIN TRANSACTION;

    DELETE FROM dbo.fact_sales;

    INSERT INTO dbo.fact_sales
        (order_id, item_no, customer_id, customer_key, material_id, order_date, sales_month, quantity, net_value, currency)
    SELECT l.order_id, l.item_no, l.customer_id, c.customer_key, l.material_id,
           l.order_date, CONVERT(CHAR(7), l.order_date, 120), l.quantity, l.net_value, l.currency
    FROM dbo.work_sales_items_latest AS l
    LEFT JOIN dbo.dim_customer AS c ON c.customer_id = l.customer_id;

    COMMIT TRANSACTION;

    -- 4. One log row
    INSERT INTO dbo.load_log (run_date, step, row_count, logged_at)
    SELECT @run_date, 'fact_sales', COUNT_BIG(*), SYSUTCDATETIME()
    FROM dbo.fact_sales;
END;
GO
