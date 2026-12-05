-- Source workload: fictitious dedicated SQL pool sqldw_sales (Azure Synapse).
-- Daily load: new customers from the external KNA1 table, the latest version of each sales item (CTAS),
-- the fact table replaced, the materialized view rebuilt, one log row with the request id.

CREATE PROCEDURE dbo.usp_load_fact_sales
    @run_date DATE
AS
BEGIN
    SET NOCOUNT ON;

    -- 1. New customers only; the key comes from the IDENTITY column
    INSERT INTO dbo.dim_customer (customer_id, customer_name, country_code, loaded_at)
    SELECT k.KUNNR, k.NAME1, k.LAND1, GETDATE()
    FROM ext.kna1 AS k
    WHERE NOT EXISTS (SELECT 1 FROM dbo.dim_customer AS d WHERE d.customer_id = k.KUNNR);

    -- 2. Latest version of each sales item, as a hashed heap work table
    IF OBJECT_ID('stg.sales_items_latest') IS NOT NULL
        DROP TABLE stg.sales_items_latest;

    CREATE TABLE stg.sales_items_latest
    WITH (DISTRIBUTION = HASH(customer_id), HEAP)
    AS
    SELECT order_id, item_no, customer_id, material_id, order_date, quantity, net_value, currency
    FROM (
        SELECT s.*,
               ROW_NUMBER() OVER (PARTITION BY s.order_id, s.item_no ORDER BY s.loaded_at DESC) AS version_no
        FROM stg.sales_items AS s
    ) AS v
    WHERE v.version_no = 1
    OPTION (LABEL = 'usp_load_fact_sales: latest items');

    -- 3. Replace the fact rows
    TRUNCATE TABLE dbo.fact_sales;

    INSERT INTO dbo.fact_sales
        (order_id, item_no, customer_id, customer_key, material_id, order_date, sales_month, quantity, net_value, currency)
    SELECT l.order_id, l.item_no, l.customer_id, c.customer_key, l.material_id,
           CAST(l.order_date AS DATE), CONVERT(CHAR(7), l.order_date, 120), l.quantity, l.net_value, l.currency
    FROM stg.sales_items_latest AS l
    LEFT JOIN dbo.dim_customer AS c ON c.customer_id = l.customer_id
    OPTION (LABEL = 'usp_load_fact_sales: fact');

    -- 4. Refresh the monthly view
    ALTER MATERIALIZED VIEW dbo.mv_customer_sales REBUILD;

    -- 5. One log row, with the request id of the fact insert
    INSERT INTO dbo.load_log (run_date, step, row_count, request_id, logged_at)
    SELECT @run_date, 'fact_sales', (SELECT COUNT_BIG(*) FROM dbo.fact_sales), r.request_id, GETDATE()
    FROM sys.dm_pdw_exec_requests AS r
    WHERE r.[label] = 'usp_load_fact_sales: fact'
      AND r.session_id = SESSION_ID();
END;
GO
