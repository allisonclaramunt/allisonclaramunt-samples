"""Fixtures for the file-ingestion sample.

No Excel file is stored in the repository: every workbook is built here, at test time, with openpyxl.

What is here:
    nb              the loader notebook's functions (nb_load_file), loaded once
    registry_rows   the orchestration-view rows of the seed script (sql/05_seed_file_registry.sql)
    seed_sql        the seed script's text, to keep the two in step
    make_workbook   writes a small .xlsx file and sets its modified time
    list_folder     lists a folder the way the notebook's lakehouse listing does
    catalog         an in-memory stand-in for the Bronze Delta tables
    run_load_group  what pl_load_files does: every row of a load group through nb_load_file
"""

import copy
import os
from pathlib import Path

import pytest
from openpyxl import Workbook
from pyspark.sql import functions as F

SAMPLE = Path(__file__).resolve().parents[1]
NOTEBOOK = SAMPLE / "fabric" / "nb_load_file.Notebook"
SQL_FOLDER = SAMPLE / "sql"

LOADED_AT = "2026-01-15T06:00:00Z"
BASE_TIME = 1767225600  # 2026-01-01 00:00:00 UTC; file ages are minutes after this

# Same values as the seed script; test_seed_sql_matches_registry keeps the two in step.
REGISTRY_ROWS = [
    {"load_group": "planning", "file_id": 1, "file_key": "budget", "folder_path": "planning/budget",
     "file_name_pattern": r"^FY\d{4}_Budget\.xlsx$", "sheet_name": "Budget", "header_row": 1,
     "target_table": "file_budget", "load_mode": "REPLACE", "source_tag_rule": r"^(FY\d{4})_"},
    {"load_group": "planning", "file_id": 2, "file_key": "forecast", "folder_path": "planning/forecast",
     "file_name_pattern": r"^FY\d{4}_Forecast_Q[1-4]\.xlsx$", "sheet_name": "Forecast", "header_row": 1,
     "target_table": "file_forecast", "load_mode": "REPLACE", "source_tag_rule": r"^(FY\d{4})_Forecast_(Q[1-4])"},
    {"load_group": "sales", "file_id": 3, "file_key": "sales_targets", "folder_path": "sales/targets",
     "file_name_pattern": r"^Sales_Targets_\d{4}\.xlsx$", "sheet_name": "Targets", "header_row": 1,
     "target_table": "file_sales_targets", "load_mode": "REPLACE", "source_tag_rule": r"_(\d{4})\.xlsx$"},
    {"load_group": "sales", "file_id": 4, "file_key": "price_list", "folder_path": "sales/prices",
     "file_name_pattern": r"^Price_List.*\.xlsx$", "sheet_name": "Prices", "header_row": 3,
     "target_table": "file_price_list", "load_mode": "FULL", "source_tag_rule": ""},
]


# ---------------------------------------------------------------------------
# Notebook and registry
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def nb(load_notebook):
    """The functions of nb_load_file (Fabric-only cells skipped)."""
    return load_notebook(NOTEBOOK)


@pytest.fixture
def registry_rows():
    """A fresh copy of the view rows, so a test can add or change a row safely."""
    return copy.deepcopy(REGISTRY_ROWS)


@pytest.fixture
def seed_sql():
    """The text of the seed script, to check the test registry against it."""
    return (SQL_FOLDER / "05_seed_file_registry.sql").read_text(encoding="utf-8")


def row_by_key(rows, file_key):
    """Find one registry row by its file_key. Example: row_by_key(rows, "budget")["target_table"] -> "file_budget"."""
    for row in rows:
        if row["file_key"] == file_key:
            return row
    raise KeyError(file_key)


@pytest.fixture
def row_for(registry_rows):
    """Look up a registry row: row_for("budget")."""

    def _row_for(file_key):
        return row_by_key(registry_rows, file_key)

    return _row_for


# ---------------------------------------------------------------------------
# Workbooks built at test time
# ---------------------------------------------------------------------------

def write_workbook(path, sheet_name, header, rows, title_lines=()):
    """Write one sheet: optional title lines, then the header, then the rows."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = sheet_name
    # Step 1: title lines above the header (a price list often has some).
    for line in title_lines:
        sheet.append(list(line))
    # Step 2: header and data rows.
    sheet.append(list(header))
    for row in rows:
        sheet.append(list(row))
    workbook.save(str(path))


def set_age(path, minutes_after_base):
    """Set the file's modified time, so 'newest' is under the test's control."""
    timestamp = BASE_TIME + minutes_after_base * 60
    os.utime(str(path), (timestamp, timestamp))


@pytest.fixture
def make_workbook(tmp_path):
    """Write a workbook under the test's files root and return its path.

    Example: make_workbook("planning/budget", "FY2026_Budget.xlsx", "Budget", header, rows, minute=5)
    """

    def _make(folder, file_name, sheet_name, header, rows, title_lines=(), minute=0):
        target_folder = tmp_path / folder
        target_folder.mkdir(parents=True, exist_ok=True)
        path = target_folder / file_name
        write_workbook(path, sheet_name, header, rows, title_lines)
        set_age(path, minute)
        return path

    return _make


@pytest.fixture
def files_root(tmp_path):
    """The root of the fake file library (the notebook's files_root)."""
    return str(tmp_path)


@pytest.fixture
def list_folder():
    """List a local folder as entries {"name", "path", "modified"}, like list_lakehouse_folder in Fabric."""

    def _list(folder):
        if not os.path.isdir(folder):
            return []
        entries = []
        for item in os.scandir(folder):
            if item.is_file():
                entries.append({
                    "name": item.name,
                    "path": item.path,
                    "modified": int(item.stat().st_mtime * 1000),
                })
        return entries

    return _list


# ---------------------------------------------------------------------------
# In-memory Bronze tables
# ---------------------------------------------------------------------------

class MemoryTable:
    """A table with the same four operations as the notebook's DeltaBronzeTable."""

    def __init__(self):
        self.df = None

    def exists(self):
        return self.df is not None

    def delete(self, condition):
        # Keep the rows the SQL condition does not select, as a Delta DELETE would.
        self.df = self.df.filter(~F.expr(condition))

    def append(self, df):
        # allowMissingColumns plays the part of Delta's mergeSchema.
        if self.df is None:
            self.df = df
        else:
            self.df = self.df.unionByName(df, allowMissingColumns=True)

    def overwrite(self, df):
        self.df = df


class MemoryCatalog:
    """Hands out MemoryTable objects by name, creating them on first use."""

    def __init__(self):
        self.tables = {}

    def get(self, name):
        if name not in self.tables:
            self.tables[name] = MemoryTable()
        return self.tables[name]

    def rows(self, name):
        """All rows of a table as dicts, sorted for stable asserts."""
        table = self.tables[name]
        records = [row.asDict() for row in table.df.collect()]
        return sorted(records, key=lambda record: sorted((k, str(v)) for k, v in record.items()))


@pytest.fixture
def catalog():
    """A fresh, empty set of Bronze tables per test."""
    return MemoryCatalog()


# ---------------------------------------------------------------------------
# One file, and one load group (what the pipeline does)
# ---------------------------------------------------------------------------

@pytest.fixture
def load_row(spark, nb, files_root, list_folder, catalog):
    """Load one registry row exactly as one ForEach iteration of pl_load_files would."""

    def _load(row):
        config = nb.config_from_parameters(
            row["file_key"], row["folder_path"], row["file_name_pattern"], row["sheet_name"],
            row["header_row"], row["target_table"], row["load_mode"], row["source_tag_rule"],
        )
        entries = list_folder(nb.join_folder(files_root, row["folder_path"]))
        return nb.load_file(spark, config, entries, catalog, LOADED_AT)

    return _load


@pytest.fixture
def run_load_group(load_row):
    """Every row of one load group, one after the other; the results come back in order."""

    def _run(rows, load_group):
        results = []
        for row in rows:
            if row["load_group"] == load_group:
                results.append(load_row(row))
        return results

    return _run
