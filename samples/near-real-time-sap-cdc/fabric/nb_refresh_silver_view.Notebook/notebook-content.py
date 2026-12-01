# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {
# META     "lakehouse": { "default_lakehouse_name": "lh_silver" }
# META   }
# META }

# MARKDOWN ********************

# # nb_refresh_silver_view
# Refreshes one Silver materialized lake view. The pipeline calls it only for a table whose Bronze version moved.
# 
# - A Silver view **renames columns only**. Its column list comes from `meta.column_map`.
# - The view is created from that list only when it is missing; otherwise it is refreshed.
# - A failure raises with the view name and the real reason, so the pipeline logs it as `failed`.

# PARAMETERS CELL ********************

silver_view = "lh_silver.sap.afru"
bronze_source = "lh_silver.mirror.AFRU"
column_map_json = "[]"

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

import json

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

def rename_lines(column_rows):
    """The SELECT lines of a rename-only view, in column order, with commas between them.

    Example: [{"column_order": "1", "source_column": "RUECK", "silver_column": "confirmation_number"},
              {"column_order": "2", "source_column": "RMZHL", "silver_column": "confirmation_counter"}]
             -> ["    RUECK AS confirmation_number,", "    RMZHL AS confirmation_counter"]
    """
    # Step 1: keep the order the column map says
    ordered = sorted(column_rows, key=lambda row: int(row["column_order"]))
    # Step 2: one "SAP name AS Silver name" line per column
    lines = []
    for row in ordered:
        lines.append("    " + row["source_column"] + " AS " + row["silver_column"] + ",")
    # Step 3: no comma after the last column
    if lines:
        lines[-1] = lines[-1].rstrip(",")
    return lines


def build_mlv_definition(view_name, source_table, column_rows):
    """The Spark SQL that creates a rename-only materialized lake view.

    Example: build_mlv_definition("lh_silver.sap.afru", "lh_silver.mirror.AFRU", rows)
             -> "CREATE MATERIALIZED LAKE VIEW IF NOT EXISTS lh_silver.sap.afru\\nAS\\nSELECT\\n    RUECK AS ...\\nFROM lh_silver.mirror.AFRU;"
    """
    if not column_rows:
        raise ValueError(view_name + ": the column map has no rows for this view")
    lines = ["CREATE MATERIALIZED LAKE VIEW IF NOT EXISTS " + view_name, "AS", "SELECT"]
    lines.extend(rename_lines(column_rows))
    lines.append("FROM " + source_table + ";")
    return "\n".join(lines)


def refresh_statement(view_name):
    """The Spark SQL that refreshes a view. Example: "REFRESH MATERIALIZED LAKE VIEW lh_silver.sap.afru"."""
    return "REFRESH MATERIALIZED LAKE VIEW " + view_name

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

# fabric-only
try:
    # Step 1: create the view from the column map when it is missing
    if not spark.catalog.tableExists(silver_view):
        spark.sql(build_mlv_definition(silver_view, bronze_source, json.loads(column_map_json)))
    # Step 2: refresh it
    spark.sql(refresh_statement(silver_view))
except Exception as error:
    raise RuntimeError(silver_view + ": " + type(error).__name__ + ": " + str(error)[:400])

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
