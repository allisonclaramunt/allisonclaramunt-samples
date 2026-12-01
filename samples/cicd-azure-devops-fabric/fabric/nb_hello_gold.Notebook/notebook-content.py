# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse": "00000000-0000-0000-0000-00000000a002",
# META       "default_lakehouse_name": "lh_gold",
# META       "default_lakehouse_workspace_id": "00000000-0000-0000-0000-00000000a001"
# META     }
# META   }
# META }

# MARKDOWN ********************

# # nb_hello_gold
# The smallest item that shows the release pattern.
# 
# - The default lakehouse above holds the **DEV** IDs, as the DEV workspace stores them in git.
# - At release time the parameter file swaps them for the QA or PROD IDs.
# - The notebook writes one small "release marker" row per run, so a post-release check can see which release ran.

# PARAMETERS CELL ********************

table_name = "hello"
release_id = "local"

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

def build_marker_row(table, release, run_utc):
    """One marker row for the gold table.

    Example: build_marker_row("hello", "rel_20261128_1", "2026-11-28T04:00:00Z")
    -> {"table_name": "hello", "release_id": "rel_20261128_1", "run_utc": "2026-11-28T04:00:00Z"}
    """
    return {"table_name": table, "release_id": release, "run_utc": run_utc}

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

# fabric-only
from datetime import datetime, timezone

# Step 1: build the marker row for this run
run_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
marker = build_marker_row(table_name, release_id, run_utc)

# Step 2: append it to the gold table of the default lakehouse
spark.createDataFrame([marker]).write.mode("append").saveAsTable("release_marker")

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
