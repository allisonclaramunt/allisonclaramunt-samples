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

# # nb_clean_erp_table
# Cleans one ERP table from the raw container into the curated container.
# 
# 1. Read the Parquet folder of the run date that `pl_copy_erp_to_raw` wrote.
# 2. Trim every text column and keep one row per business key.
# 3. Add the lineage columns `_source_table` and `_run_date`.
# 4. Overwrite the curated Delta table and return a JSON result.

# PARAMETERS CELL ********************

table_name = "VBAK"
run_date = "2026-11-30"

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

import json

from pyspark.sql import functions as F

# Business key of each ERP table: one row per key survives the cleaning
KEY_COLUMNS = {
    "VBAK": ["VBELN"],
    "VBAP": ["VBELN", "POSNR"],
    "KNA1": ["KUNNR"],
}

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# MARKDOWN ********************

# ## Paths
# The raw container holds the Parquet copies, the curated container the cleaned Delta tables.

# CELL ********************

# fabric-only
RAW_ROOT = "abfss://00000000-0000-0000-0000-0000000040c1@onelake.dfs.fabric.microsoft.com/00000000-0000-0000-0000-0000000040b1/Files/raw/erp"
CURATED_ROOT = "abfss://00000000-0000-0000-0000-0000000040c1@onelake.dfs.fabric.microsoft.com/00000000-0000-0000-0000-0000000040b2/Tables"

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

def trim_strings(df):
    """Trim every string column. Example: ' 0000100023 ' -> '0000100023'."""
    for name, data_type in df.dtypes:
        if data_type == "string":
            df = df.withColumn(name, F.trim(F.col(name)))
    return df


def drop_duplicate_keys(df, key_columns):
    """Keep one row per business key. Example: two VBAK rows for 4500000101 -> one."""
    return df.dropDuplicates(key_columns)


def add_lineage(df, table_name, run_date):
    """Add _source_table and _run_date at the end, so every row says where it came from."""
    return df.withColumn("_source_table", F.lit(table_name)).withColumn("_run_date", F.lit(run_date))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# fabric-only
raw_path = "%s/%s/%s" % (RAW_ROOT, table_name, run_date)
curated_path = "%s/%s" % (CURATED_ROOT, table_name.lower())

if not notebookutils.fs.exists(raw_path):
    notebookutils.notebook.exit(json.dumps({"status": "skipped", "table": table_name, "reason": "no raw folder"}))

raw = spark.read.parquet(raw_path)
clean = add_lineage(drop_duplicate_keys(trim_strings(raw), KEY_COLUMNS[table_name]), table_name, run_date)
clean.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(curated_path)

notebookutils.notebook.exit(json.dumps({"status": "ok", "table": table_name, "rows": clean.count()}))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
