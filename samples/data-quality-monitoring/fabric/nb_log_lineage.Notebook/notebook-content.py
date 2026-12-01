# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {}
# META }

# MARKDOWN ********************

# # Log table lineage
# Writes one row per target table, source table and run into `meta.table_lineage`, with the source's role.
# 
# - **Shared read helper:** `read_with_lineage` reads a table and notes it as a source, so a notebook that reads through it gets lineage with no code of its own.
# - **Roles:** grain, text, master_data, lookup, fact_source.
# - **Two ways to use it:** `%run nb_log_lineage` from a build notebook, or run it from a pipeline with `sources_json`.

# PARAMETERS CELL ********************

run_id = "local-run"
target_table = "lh_gold.fact_billing"
sources_json = "[]"
meta_jdbc_url = "<sqldb-meta-jdbc-url>"

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

import json
from datetime import datetime

from pyspark.sql import types as T

SOURCE_ROLES = ("grain", "text", "master_data", "lookup", "fact_source")

LINEAGE_SCHEMA = T.StructType([
    T.StructField("run_id", T.StringType()),
    T.StructField("target_table", T.StringType()),
    T.StructField("source_table", T.StringType()),
    T.StructField("source_role", T.StringType()),
    T.StructField("recorded_at", T.TimestampType()),
])

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

def check_role(role):
    """Stop on a role the lineage table does not know.

    Example: check_role("text") -> "text"; check_role("misc") raises ValueError
    """
    if role not in SOURCE_ROLES:
        raise ValueError(f"Unknown source role '{role}'. Use one of {list(SOURCE_ROLES)}")
    return role


def read_with_lineage(read_table, sources, table_name, role):
    """Shared read helper: read a table and note it as a source of the current target.

    Example: df = read_with_lineage(read_table, sources, "lh_silver.kna1", "master_data")
             sources -> [("lh_silver.kna1", "master_data")]
    """
    # Step 1: refuse an unknown role before reading anything
    check_role(role)
    # Step 2: note the source, then read it
    sources.append((table_name, role))
    return read_table(table_name)


def unique_sources(sources):
    """Drop repeated (source, role) pairs, keeping the first; a notebook may read a table twice.

    Example: [("a", "grain"), ("a", "grain"), ("b", "text")] -> [("a", "grain"), ("b", "text")]
    """
    seen = set()
    kept = []
    for source in sources:
        pair = (source[0], source[1])
        if pair not in seen:
            seen.add(pair)
            kept.append(pair)
    return kept


def build_lineage_rows(run_id, target_table, sources, recorded_at):
    """One row per target, source and run.

    Example: build_lineage_rows("run-1", "lh_gold.fact_billing", [("lh_silver.vbrp", "grain")], t)
             -> [("run-1", "lh_gold.fact_billing", "lh_silver.vbrp", "grain", t)]
    """
    rows = []
    for source_table, role in unique_sources(sources):
        check_role(role)
        rows.append((run_id, target_table, source_table, role, recorded_at))
    return rows


def parse_sources_json(text):
    """Read the pipeline parameter that lists the sources.

    Example: '[["lh_silver.vbrp", "grain"]]' -> [("lh_silver.vbrp", "grain")]
    """
    sources = []
    for item in json.loads(text):
        sources.append((item[0], item[1]))
    return sources


def lineage_dataframe(spark, rows):
    """The lineage rows as a DataFrame with the meta.table_lineage columns.

    Example: lineage_dataframe(spark, rows).count() -> len(rows)
    """
    return spark.createDataFrame(rows, LINEAGE_SCHEMA)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

# fabric-only
def write_lineage_rows(lineage_df):
    """Append the rows to meta.table_lineage in the metadata database."""
    token = notebookutils.credentials.getToken("https://database.windows.net/")
    (
        lineage_df.write.format("jdbc")
        .option("url", meta_jdbc_url)
        .option("dbtable", "meta.table_lineage")
        .option("accessToken", token)
        .mode("append")
        .save()
    )


# When run from a pipeline: write the sources passed as a parameter
pipeline_sources = parse_sources_json(sources_json)
if pipeline_sources:
    recorded_at = datetime.utcnow().replace(microsecond=0)
    rows = build_lineage_rows(run_id, target_table, pipeline_sources, recorded_at)
    write_lineage_rows(lineage_dataframe(spark, rows))

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
