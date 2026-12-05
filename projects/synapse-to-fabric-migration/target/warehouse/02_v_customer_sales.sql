-- Fabric Warehouse wh_sales: monthly sales per customer.
-- The dedicated pool kept this as a materialized view, which Fabric Warehouse does not have.
-- A plain view over fact_sales gives the same rows; if it ever gets slow, the load procedure can fill a
-- table with the same columns instead.

CREATE VIEW dbo.v_customer_sales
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
