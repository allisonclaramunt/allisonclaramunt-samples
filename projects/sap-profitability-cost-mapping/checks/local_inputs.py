"""Shared local helpers: find the repo tools, read the fake SAP files, rename them the way Silver does,
and build the Gold fact with the old (name-based) or the new (field-code) transformation.

Used by make_snapshots.py, compare_snapshots.py and the tests. Needs PySpark only for the Spark parts.
"""

import csv
import json
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
DATA = PROJECT / "data"
FABRIC = PROJECT / "fabric"
BEFORE_RENAME = "column_map_before_rename.csv"
AFTER_RENAME = "column_map_after_rename.csv"
SYSTEMS = [("SYS_A", "CE1OC01", "ce1oc01_sys_a.csv"), ("SYS_B", "CE1OC02", "ce1oc02_sys_b.csv")]


def find_notebook_loader():
    """Import load_notebook from tools/notebook_loader.py in the first parent folder that has it."""
    for folder in PROJECT.parents:
        if (folder / "tools" / "notebook_loader.py").exists():
            sys.path.insert(0, str(folder / "tools"))
            from notebook_loader import load_notebook
            return load_notebook
    raise FileNotFoundError("tools/notebook_loader.py not found above %s" % PROJECT)


def read_csv_rows(file_name):
    """A data file as a list of dicts of text; blank cells stay blank strings, as in SAP."""
    with open(DATA / file_name, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def read_rule():
    """data/reconcile_rule.json as a dict."""
    return json.loads((DATA / "reconcile_rule.json").read_text(encoding="utf-8"))


def read_kpi_rows():
    """data/kpi_field.csv (the meta.kpi_field seed) with sign as int."""
    rows = read_csv_rows("kpi_field.csv")
    for row in rows:
        row["sign"] = int(row["sign"])
    return rows


def read_sap_frame(spark, file_name):
    """A fake SAP table as a Spark DataFrame of strings (blank stays "", never NULL)."""
    from pyspark.sql.types import StringType, StructField, StructType
    rows = read_csv_rows(file_name)
    columns = list(rows[0].keys())
    schema = StructType([StructField(name, StringType(), True) for name in columns])
    return spark.createDataFrame([tuple(row[name] for name in columns) for row in rows], schema)


def rename_like_silver(df, column_map_file, sap_table):
    """Rename SAP columns to Silver names with a column map file, as the Silver view does."""
    renamed = df
    for row in read_csv_rows(column_map_file):
        if row["sap_table"] == sap_table:
            renamed = renamed.withColumnRenamed(row["source_column"], row["silver_column"])
    return renamed


def silver_frame(spark, source_system, column_map_file):
    """The Silver rows of one system, named with the given column map."""
    for system, sap_table, file_name in SYSTEMS:
        if system == source_system:
            return rename_like_silver(read_sap_frame(spark, file_name), column_map_file, sap_table)
    raise ValueError("unknown system %s" % source_system)


def build_fact(spark, transform, column_map_file):
    """Both SAP systems through `transform(silver_df, kpi_rows, system)`, unioned by name, plus all warnings."""
    kpi_rows = read_kpi_rows()
    fact, warnings = None, []
    for system, _, _ in SYSTEMS:
        gold, system_warnings = transform(silver_frame(spark, system, column_map_file), kpi_rows, system)
        warnings += system_warnings
        fact = gold if fact is None else fact.unionByName(gold, allowMissingColumns=True)
    return fact, warnings


def snapshot_of(reconcile_nb, fact, key_columns):
    """A Spark fact as a snapshot of the reconcile notebook: (name, type) columns and typed rows."""
    from pyspark.sql import functions as F
    columns = [(field.name, field.dataType.simpleString()) for field in fact.schema.fields]
    records = [row.asDict() for row in fact.select([F.col(name).cast("string") for name, _ in columns]).collect()]
    return reconcile_nb.make_snapshot(columns, records, key_columns)
