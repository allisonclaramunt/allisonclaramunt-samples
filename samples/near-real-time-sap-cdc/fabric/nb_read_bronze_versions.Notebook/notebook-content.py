# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "jupyter", "jupyter_kernel_name": "python3.11" },
# META   "dependencies": {}
# META }

# MARKDOWN ********************

# # nb_read_bronze_versions
# The Bronze change check. A pure-Python notebook: no Spark session.
# 
# For each table of the load group it lists the Delta transaction log of the mirrored table and takes the latest commit version.
# The pipeline compares that version with the one Silver consumed last time.
# 
# - **Early history aged out is fine.** Delta checkpointing removes early commit files; the latest version is still known.
# - **An unreadable log is not "no change".** It returns version -1, and the pipeline logs the table as `failed`.

# PARAMETERS CELL ********************

tables_json = "[]"
bronze_tables_root = "<onelake-path-to-mirrored-tables>"

# METADATA ********************

# META { "language": "python", "language_group": "jupyter_python" }

# CELL ********************

import json

UNREADABLE_VERSION = -1

# METADATA ********************

# META { "language": "python", "language_group": "jupyter_python" }

# CELL ********************

def commit_version(file_name):
    """The Delta version a transaction-log file stands for, or None for any other file.

    Example: commit_version("00000000000000000012.json") -> 12
             commit_version("00000000000000000010.checkpoint.parquet") -> 10
             commit_version("_last_checkpoint") -> None
    """
    # Step 1: the version is the 20-digit prefix of the file name
    prefix = file_name.split(".")[0]
    if len(prefix) != 20 or not prefix.isdigit():
        return None
    # Step 2: only commit and checkpoint files count
    if file_name.endswith(".json") or ".checkpoint." in file_name:
        return int(prefix)
    return None


def latest_version_from_log(file_names):
    """The latest Delta version in a transaction-log listing, or None if the listing holds none.

    Example: ["00000000000000000010.checkpoint.parquet", "00000000000000000011.json",
              "00000000000000000012.json"] -> 12   (versions 0 to 9 already aged out)
    """
    versions = []
    for file_name in file_names:
        version = commit_version(file_name)
        if version is not None:
            versions.append(version)
    if not versions:
        return None
    return max(versions)


def add_bronze_versions(table_rows, listings_by_table):
    """Copy each table row and add its Bronze version (-1 when the log could not be read).

    Example: add_bronze_versions([{"sap_table": "AFRU", "silver_version_consumed": 11}],
                                 {"AFRU": ["00000000000000000012.json"]})
             -> [{"sap_table": "AFRU", "silver_version_consumed": 11, "bronze_version": 12}]
    """
    result = []
    for row in table_rows:
        listing = listings_by_table.get(row["sap_table"], [])
        version = latest_version_from_log(listing)
        enriched = dict(row)
        enriched["bronze_version"] = UNREADABLE_VERSION if version is None else version
        result.append(enriched)
    return result

# METADATA ********************

# META { "language": "python", "language_group": "jupyter_python" }

# CELL ********************

# fabric-only
def list_delta_log(sap_table):
    """File names in a mirrored table's _delta_log folder, or [] when it cannot be read."""
    path = bronze_tables_root + "/" + sap_table + "/_delta_log"
    try:
        return [item.name for item in notebookutils.fs.ls(path)]
    except Exception:
        return []


table_rows = json.loads(tables_json)
listings = {}
for table_row in table_rows:
    listings[table_row["sap_table"]] = list_delta_log(table_row["sap_table"])
notebookutils.notebook.exit(json.dumps(add_bronze_versions(table_rows, listings)))

# METADATA ********************

# META { "language": "python", "language_group": "jupyter_python" }
