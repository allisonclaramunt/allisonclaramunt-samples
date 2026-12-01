"""Shared helpers for the dimension tests: paths, the CSV reader, notebook loading and the two sample builds."""

import re
from pathlib import Path

from pyspark.sql import functions as F

SAMPLE_DIR = Path(__file__).resolve().parents[1]
FABRIC_DIR = SAMPLE_DIR / "fabric"
DATA_DIR = SAMPLE_DIR / "data"
SQL_DIR = SAMPLE_DIR / "sql"


def read_sample_csv(spark, file_name):
    """Read one CSV of data/ the way Silver holds it.

    Every field stays text (leading zeros kept), "" stays blank, NULL becomes NULL, valid_from becomes a date.
    Example: read_sample_csv(spark, "kna1_sys_a.csv")
    """
    df = (
        spark.read.option("header", True)
        .option("nullValue", "NULL")
        .option("encoding", "UTF-8")
        .csv(str(DATA_DIR / file_name))
    )
    # History start as a date
    if "valid_from" in df.columns:
        df = df.withColumn("valid_from", F.to_date("valid_from"))
    # Column order as a number
    if "column_order" in df.columns:
        df = df.withColumn("column_order", F.col("column_order").cast("int"))
    return df


def load_library(load_notebook):
    """Load the shared library notebook. Example: lib = load_library(load_notebook)"""
    return load_notebook(FABRIC_DIR / "nb_lib_dimensions.Notebook")


def load_with_library(load_notebook, item_name):
    """Load a dimension notebook with the library's names already defined, as %run does in Fabric.

    Example: nb = load_with_library(load_notebook, "nb_dim_customer.Notebook")
    """
    library = load_library(load_notebook)
    return load_notebook(FABRIC_DIR / item_name, **vars(library))


def build_country(spark, load_notebook):
    """Build the sample country dimension from the CSV files."""
    nb = load_with_library(load_notebook, "nb_dim_country.Notebook")
    column_map = read_sample_csv(spark, "meta_column_map.csv")
    t005_sys_a = read_sample_csv(spark, "t005_sys_a.csv")
    t005_sys_b = read_sample_csv(spark, "t005_sys_b.csv")
    t005t = read_sample_csv(spark, "t005t.csv")
    return nb.build_country_dimension(column_map, t005_sys_a, t005_sys_b, t005t).cache()


def build_customer(spark, load_notebook, country_dimension):
    """Build the sample customer dimension from the CSV files and the country dimension."""
    nb = load_with_library(load_notebook, "nb_dim_customer.Notebook")
    column_map = read_sample_csv(spark, "meta_column_map.csv")
    kna1_sys_a = read_sample_csv(spark, "kna1_sys_a.csv")
    kna1_sys_b = read_sample_csv(spark, "kna1_sys_b.csv")
    return nb.build_customer_dimension(column_map, kna1_sys_a, kna1_sys_b, country_dimension).cache()


_BUILT = {}


def sample_dimensions(spark, load_notebook):
    """Build both sample dimensions once per test run and share them between test modules.

    Example: country_dim, customer_dim = sample_dimensions(spark, load_notebook)
    """
    if "country" not in _BUILT:
        _BUILT["country"] = build_country(spark, load_notebook)
        _BUILT["customer"] = build_customer(spark, load_notebook, _BUILT["country"])
    return _BUILT["country"], _BUILT["customer"]


def versions_of(df, code_column, code):
    """Return one member's rows, oldest first. Example: versions_of(dim, "CountryCode", "CZ")"""
    rows = df.filter(F.col(code_column) == code).collect()
    return sorted(rows, key=lambda row: row["valid_from"])


def sql_string_literals(line):
    """Return the N'...' strings of one SQL line, with '' turned back into '.

    Example: "(N'a', N'it''s')" -> ["a", "it's"]
    """
    found = re.findall(r"N'((?:[^']|'')*)'", line)
    return [text.replace("''", "'") for text in found]


def registered_dq_checks():
    """Read the seed rows of sql/02_meta_dq_check.sql as dicts."""
    checks = []
    text = (SQL_DIR / "02_meta_dq_check.sql").read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.strip().startswith("(N'"):
            name, target, severity, rule, check_sql = sql_string_literals(line)
            checks.append({"check_name": name, "target_table": target, "severity": severity,
                           "rule_text": rule, "check_sql": check_sql})
    return checks
