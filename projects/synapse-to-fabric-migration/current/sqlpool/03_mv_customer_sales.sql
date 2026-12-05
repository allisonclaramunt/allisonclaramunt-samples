-- Source workload: fictitious dedicated SQL pool sqldw_sales (Azure Synapse).
-- Monthly sales per customer, kept up to date by the pool itself.

CREATE MATERIALIZED VIEW dbo.mv_customer_sales
WITH (DISTRIBUTION = HASH(customer_id))
AS
SELECT
    customer_id,
    sales_month,
    currency,
    COUNT_BIG(*)    AS item_count,
    SUM(net_value)  AS net_value
FROM dbo.fact_sales
GROUP BY customer_id, sales_month, currency;
GO
