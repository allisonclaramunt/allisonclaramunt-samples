-- Fabric Warehouse wh_sales: the tables of the dedicated SQL pool, rewritten.
-- What changed (findings of migration/tsql_compat.py on current/sqlpool/02_tables.sql):
--   * the distribution and index options are gone: Fabric stores every table as columnar Delta Parquet;
--   * text is VARCHAR (UTF-8), date-times are DATETIME2(6), MONEY is DECIMAL(19,4);
--   * dim_customer.customer_key is a plain BIGINT, filled by the load procedure (current max + ROW_NUMBER);
--   * stg.sales_items is gone: the procedure reads lh_silver.dbo.sales_items by a cross-database query.

CREATE TABLE dbo.dim_customer
(
    customer_key   BIGINT         NOT NULL,
    customer_id    VARCHAR(10)    NOT NULL,
    customer_name  VARCHAR(35)    NULL,
    country_code   VARCHAR(3)     NULL,
    loaded_at      DATETIME2(6)   NOT NULL
);
GO

CREATE TABLE dbo.fact_sales
(
    order_id      VARCHAR(10)     NOT NULL,
    item_no       VARCHAR(6)      NOT NULL,
    customer_id   VARCHAR(10)     NOT NULL,
    customer_key  BIGINT          NULL,
    material_id   VARCHAR(18)     NULL,
    order_date    DATE            NULL,
    sales_month   CHAR(7)         NULL,
    quantity      DECIMAL(13,3)   NULL,
    net_value     DECIMAL(19,4)   NULL,
    currency      VARCHAR(5)      NULL
);
GO

CREATE TABLE dbo.load_log
(
    run_date    DATE           NOT NULL,
    step        VARCHAR(50)    NOT NULL,
    row_count   BIGINT         NULL,
    logged_at   DATETIME2(6)   NOT NULL
);
GO
