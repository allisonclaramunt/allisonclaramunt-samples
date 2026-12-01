"""Plain helpers for the data-quality tests: paths, the fixed run time, a local table reader and a check builder."""

import csv
from datetime import datetime
from pathlib import Path

from pyspark.sql import types as T

SAMPLE = Path(__file__).resolve().parents[1]
DATA = SAMPLE / "data"
FABRIC = SAMPLE / "fabric"

# The fixed run time of every test: 2026-11-28 06:00 UTC.
RUN_AT = datetime(2026, 11, 28, 6, 0, 0)

# Every column of meta.dq_check, so a test can build a check with only the fields it needs.
CHECK_FIELDS = (
    "check_id", "check_name", "check_type", "target_workspace", "target_lakehouse", "target_table",
    "column_name", "key_columns", "row_filter", "ref_workspace", "ref_lakehouse", "ref_table",
    "ref_column", "allowed_values", "max_age_hours", "min_rows", "tolerance_pct", "severity", "is_active",
)


def read_header(path):
    """The column names in the first line of a CSV file."""
    with open(path, newline="", encoding="utf-8") as handle:
        return next(csv.reader(handle))


def load_csv_table(spark, path):
    """Load a fake table with every column as text, the way SAP-shaped files arrive. Works for an empty file."""
    fields = []
    for name in read_header(path):
        fields.append(T.StructField(name, T.StringType()))
    return spark.read.csv(str(path), header=True, schema=T.StructType(fields))


def read_check_rows():
    """The check configuration in data/dq_check.csv, as the notebook gets it from meta.dq_check."""
    with open(DATA / "dq_check.csv", newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def make_reader(frames):
    """A local stand-in for the lakehouse reader: finds a table by "lakehouse.table"."""

    def read_table(ref):
        key = f"{ref.lakehouse}.{ref.table}"
        if key not in frames:
            raise KeyError(f"Table {key} not found")
        return frames[key]

    return read_table


def make_check(**fields):
    """A check row with every config field blank except the defaults below and the ones given."""
    check = {}
    for name in CHECK_FIELDS:
        check[name] = ""
    check["target_workspace"] = "ws_gold"
    check["target_lakehouse"] = "lh_gold"
    check["severity"] = "high"
    check["is_active"] = "1"
    check.update(fields)
    return check
