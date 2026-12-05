-- Source workload: fictitious dedicated SQL pool sqldw_sales (Azure Synapse).
-- Staging, dimension, fact and log tables, each with its distribution and index choice.

-- Loaded by nb_build_sales_items through the Synapse Spark connector
CREATE TABLE stg.sales_items
(
    order_id     NVARCHAR(10)   NOT NULL,
    item_no      NVARCHAR(6)    NOT NULL,
    customer_id  NVARCHAR(10)   NOT NULL,
    material_id  NVARCHAR(18)   NULL,
    order_date   DATETIME       NULL,
    quantity     DECIMAL(13,3)  NULL,
    net_value    DECIMAL(15,2)  NULL,
    currency     NVARCHAR(5)    NULL,
    loaded_at    DATETIME       NOT NULL
)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO

-- Small dimension, copied to every distribution
CREATE TABLE dbo.dim_customer
(
    customer_key   INT IDENTITY(1, 1) NOT NULL,
    customer_id    NVARCHAR(10)       NOT NULL,
    customer_name  NVARCHAR(35)       NULL,
    country_code   NVARCHAR(3)        NULL,
    loaded_at      DATETIME           NOT NULL
)
WITH (DISTRIBUTION = REPLICATE, CLUSTERED COLUMNSTORE INDEX);
GO

-- Fact table, hashed on the customer so the customer joins stay local
CREATE TABLE dbo.fact_sales
(
    order_id      NVARCHAR(10)   NOT NULL,
    item_no       NVARCHAR(6)    NOT NULL,
    customer_id   NVARCHAR(10)   NOT NULL,
    customer_key  INT            NULL,
    material_id   NVARCHAR(18)   NULL,
    order_date    DATE           NULL,
    sales_month   CHAR(7)        NULL,
    quantity      DECIMAL(13,3)  NULL,
    net_value     MONEY          NULL,
    currency      NVARCHAR(5)    NULL
)
WITH (DISTRIBUTION = HASH(customer_id), CLUSTERED COLUMNSTORE INDEX);
GO

CREATE TABLE dbo.load_log
(
    run_date    DATE           NOT NULL,
    step        NVARCHAR(50)   NOT NULL,
    row_count   BIGINT         NULL,
    request_id  NVARCHAR(32)   NULL,
    logged_at   DATETIME       NOT NULL
)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO
