"""Fixtures for the production hours sample: its notebooks and its SAP-shaped data, renamed the way Silver renames it."""

import csv
from pathlib import Path

import pandas as pd
import pytest

SAMPLE = Path(__file__).resolve().parent.parent
FABRIC = SAMPLE / "fabric"
DATA = SAMPLE / "data"


def read_csv_rows(file_name):
    """A sample CSV as a list of dicts of text. Blank cells stay blank strings, as in SAP."""
    with open(DATA / file_name, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def column_map_for(sap_table):
    """The meta.column_map rows of one SAP table, from data/column_map.csv."""
    return [row for row in read_csv_rows("column_map.csv") if row["sap_table"] == sap_table]


def read_text_frame(spark, file_name):
    """A sample CSV as a Spark DataFrame of strings (blank stays "", never NULL)."""
    frame = pd.read_csv(DATA / file_name, dtype=str, keep_default_na=False)
    return spark.createDataFrame(frame)


def rename_like_silver(df, sap_table):
    """Rename SAP columns to Silver names with the column map, as the Silver view does."""
    renamed = df
    for row in column_map_for(sap_table):
        renamed = renamed.withColumnRenamed(row["source_column"], row["silver_column"])
    return renamed


@pytest.fixture(scope="module")
def gold_nb(load_notebook):
    return load_notebook(FABRIC / "nb_refresh_gold_workcentre.Notebook")


@pytest.fixture(scope="module")
def health_nb(load_notebook):
    return load_notebook(FABRIC / "nb_check_cycle_health.Notebook")


@pytest.fixture(scope="module")
def bronze_nb(load_notebook):
    return load_notebook(FABRIC / "nb_read_bronze_versions.Notebook")


@pytest.fixture(scope="module")
def silver_nb(load_notebook):
    return load_notebook(FABRIC / "nb_refresh_silver_view.Notebook")


@pytest.fixture(scope="module")
def confirmations(spark):
    return rename_like_silver(read_text_frame(spark, "afru.csv"), "AFRU")


@pytest.fixture(scope="module")
def operations(spark):
    return rename_like_silver(read_text_frame(spark, "operations.csv"), "OPERATIONS")


@pytest.fixture(scope="module")
def targets(spark):
    return read_text_frame(spark, "targets.csv")


@pytest.fixture(scope="module")
def run_log_rows():
    return read_csv_rows("run_log_sample.csv")


@pytest.fixture(scope="module")
def afru_column_map():
    return column_map_for("AFRU")
