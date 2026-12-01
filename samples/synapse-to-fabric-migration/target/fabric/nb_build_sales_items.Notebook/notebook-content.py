# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse": "00000000-0000-0000-0000-0000000040b2",
# META       "default_lakehouse_name": "lh_silver",
# META       "default_lakehouse_workspace_id": "00000000-0000-0000-0000-0000000040c1"
# META     }
# META   }
# META }

# MARKDOWN ********************

# # nb_build_sales_items
# Joins the curated sales headers (VBAK), items (VBAP) and customers (KNA1) into one row per sales item,
# writes it to curated and loads it into the staging table of the dedicated SQL pool.

# CELL ********************

%%configure -f
{
    "driverMemory": "28g",
    "driverCores": 4,
    "executorMemory": "28g",
    "executorCores": 4,
    "numExecutors": 2
}

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# PARAMETERS CELL ********************

run_date = "2026-11-30"

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

from pyspark.sql import functions as F

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

def build_sales_items(orders, items, customers):
    """One row per sales item with the order date, customer and currency of its header.

    Example: VBAP 4500000101 / 000010 + VBAK 4500000101 (KUNNR 0000100023, EUR)
    -> order_id 4500000101, item_no 000010, customer_id 0000100023, currency EUR.
    """
    header = orders.select(
        F.col("VBELN").alias("order_id"),
        F.col("KUNNR").alias("customer_id"),
        F.to_date("ERDAT", "yyyyMMdd").alias("order_date"),
        F.col("WAERK").alias("currency"),
    )
    lines = items.select(
        F.col("VBELN").alias("order_id"),
        F.col("POSNR").alias("item_no"),
        F.col("MATNR").alias("material_id"),
        F.col("KWMENG").cast("decimal(13,3)").alias("quantity"),
        F.col("NETWR").cast("decimal(15,2)").alias("net_value"),
    )
    known_customers = customers.select(F.col("KUNNR").alias("customer_id"))
    return (
        lines.join(header, "order_id", "inner")
        .join(known_customers, "customer_id", "left")
        .withColumn("loaded_at", F.current_timestamp())
    )

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# fabric-only
CURATED_ROOT = "abfss://00000000-0000-0000-0000-0000000040c1@onelake.dfs.fabric.microsoft.com/00000000-0000-0000-0000-0000000040b2/Tables"

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# fabric-only
# MANUAL REVIEW: Synapse dedicated-pool connector (synapsesql). Remove the write: wh_sales reads lh_silver.dbo.<table> by a cross-database query (target/warehouse).
import com.microsoft.spark.sqlanalytics
from com.microsoft.spark.sqlanalytics.Constants import Constants

orders = spark.read.format("delta").load(CURATED_ROOT + "/vbak")
items = spark.read.format("delta").load(CURATED_ROOT + "/vbap")
customers = spark.read.format("delta").load(CURATED_ROOT + "/kna1")

sales_items = build_sales_items(orders, items, customers)
sales_items.write.format("delta").mode("overwrite").save(CURATED_ROOT + "/sales_items")

# Load the staging table of the dedicated SQL pool through the Synapse connector
sales_items.write.mode("overwrite").synapsesql("sqldw_sales.stg.sales_items", Constants.INTERNAL)
sales_items.createOrReplaceTempView("sales_items_check")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# MAGIC %%sql
# MAGIC SELECT currency, COUNT(*) AS items, SUM(net_value) AS net_value
# MAGIC FROM sales_items_check
# MAGIC GROUP BY currency
# MAGIC ORDER BY currency

# METADATA ********************

# META {
# META   "language": "sparksql",
# META   "language_group": "synapse_pyspark"
# META }
