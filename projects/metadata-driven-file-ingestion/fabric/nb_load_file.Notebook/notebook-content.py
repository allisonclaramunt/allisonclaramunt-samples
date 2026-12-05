# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse_name": "lh_bronze"
# META     }
# META   }
# META }

# MARKDOWN ********************

# # nb_load_file
# Loads one registered Excel file raw into a Bronze Delta table.
# 
# The pipeline `pl_load_files` runs this notebook once per file of a load group, with the values of one row of
# `meta.v_file_orchestration`. Nothing in this notebook knows about a specific file: a new file is a new control row.
# 
# **Steps**
# 1. Find the newest file in the folder whose name matches the registered pattern.
# 2. Read the sheet with every column as text (leading zeros survive, nothing is typed).
# 3. Add the lineage columns `_source_file`, `_source_tag`, `_loaded_at`.
# 4. Write: **REPLACE** deletes the rows of this source tag, then appends. **FULL** overwrites the table.
# 5. Return a JSON result. A failed file raises, so the pipeline logs it and moves on to the other files.

# MARKDOWN ********************

# ## Parameters
# | Parameter | Example | Meaning |
# |---|---|---|
# | `file_key` | `budget` | Short readable name of the file, used in results and logs |
# | `folder_path` | `planning/budget` | Folder under `files_root` |
# | `file_name_pattern` | `^FY\d{4}_Budget\.xlsx$` | Regex on the file name; the newest match is loaded |
# | `sheet_name` | `Budget` | Worksheet to read |
# | `header_row` | `1` | Row that holds the column names (1 = first row) |
# | `target_table` | `file_budget` | Bronze Delta table |
# | `load_mode` | `REPLACE` | `REPLACE` = replace this file's rows; `FULL` = overwrite the table; anything else fails |
# | `source_tag_rule` | `^(FY\d{4})_` | Regex on the file name; its capture groups, joined by `_`, form the source tag. Empty = file name without extension |
# | `files_root` | `Files/business_files` | Root folder of the synced file library in the default lakehouse |

# PARAMETERS CELL ********************

file_key = "budget"
folder_path = "planning/budget"
file_name_pattern = r"^FY\d{4}_Budget\.xlsx$"
sheet_name = "Budget"
header_row = 1
target_table = "file_budget"
load_mode = "REPLACE"
source_tag_rule = r"^(FY\d{4})_"
files_root = "Files/business_files"

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Imports and constants

# CELL ********************

import json
import re
from datetime import datetime, timezone

import pandas as pd
from pyspark.sql import functions as F
from pyspark.sql.types import StringType, StructField, StructType

LOAD_MODES = ("REPLACE", "FULL")
SOURCE_FILE_COLUMN = "_source_file"
SOURCE_TAG_COLUMN = "_source_tag"
LOADED_AT_COLUMN = "_loaded_at"

# Characters a Delta column name cannot hold (plus "." which Spark reads as a struct path).
INVALID_NAME_CHARACTERS = " ,;{}()\n\t=."

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 1. Control row: one row of the orchestration view

# CELL ********************

def config_from_parameters(file_key, folder_path, file_name_pattern, sheet_name, header_row,
                           target_table, load_mode, source_tag_rule):
    """Bundle the notebook parameters into one dict: the file's control row.

    Example: config_from_parameters("budget", "planning/budget", ..., "REPLACE", "^(FY\\d{4})_")
             -> {"file_key": "budget", ..., "load_mode": "REPLACE", ...}
    """
    return {
        "file_key": file_key,
        "folder_path": folder_path,
        "file_name_pattern": file_name_pattern,
        "sheet_name": sheet_name,
        "header_row": int(header_row),
        "target_table": target_table,
        "load_mode": str(load_mode).strip().upper(),
        "source_tag_rule": source_tag_rule or "",
    }


def validate_config(config):
    """Fail fast on a control row the loader cannot honour.

    Example: validate_config({"load_mode": "APPEND", ...}) -> ValueError("Unknown load mode 'APPEND' ...")
    """
    # Step 1: the load mode must be one we know.
    if config["load_mode"] not in LOAD_MODES:
        raise ValueError("Unknown load mode '{}'; expected one of {}".format(config["load_mode"], LOAD_MODES))
    # Step 2: the header row counts from 1.
    if config["header_row"] < 1:
        raise ValueError("header_row must be 1 or more, got {}".format(config["header_row"]))
    # Step 3: the pattern must be a valid regex.
    re.compile(config["file_name_pattern"])


def join_folder(files_root, folder_path):
    """Join the library root and the registered folder.

    Example: join_folder("Files/business_files/", "/planning/budget") -> "Files/business_files/planning/budget"
    """
    return files_root.rstrip("/") + "/" + folder_path.strip("/")

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 2. Find the file
# The folder is listed as entries `{"name", "path", "modified"}`. The listing itself touches the lakehouse, so it sits in
# a Fabric-only cell further down; the choice of file is plain logic.

# CELL ********************

def is_excel_candidate(file_name):
    """True for a real .xlsx file; False for Excel lock files and other types.

    Example: is_excel_candidate("FY2026_Budget.xlsx") -> True; is_excel_candidate("~$FY2026_Budget.xlsx") -> False
    """
    if file_name.startswith("~$"):
        return False
    return file_name.lower().endswith(".xlsx")


def matching_entries(entries, file_name_pattern):
    """Keep the entries whose name matches the registered pattern (case-insensitive).

    Example: pattern "^FY\\d{4}_Budget\\.xlsx$" keeps "FY2026_Budget.xlsx", drops "FY2026_Budget_copy.xlsx".
    """
    pattern = re.compile(file_name_pattern, re.IGNORECASE)
    matches = []
    for entry in entries:
        if is_excel_candidate(entry["name"]) and pattern.search(entry["name"]):
            matches.append(entry)
    return matches


def pick_newest_match(entries, file_name_pattern):
    """Return the most recently modified entry that matches the pattern.

    Example: FY2025_Budget.xlsx (older) and FY2026_Budget.xlsx (newer) -> the FY2026 entry.
    """
    # Step 1: keep the matching files only.
    matches = matching_entries(entries, file_name_pattern)
    if not matches:
        raise FileNotFoundError("No file matches pattern '{}'".format(file_name_pattern))
    # Step 2: newest first; the name breaks a tie so the choice is always the same.
    ordered = sorted(matches, key=lambda entry: (entry["modified"], entry["name"]))
    return ordered[-1]


def derive_source_tag(file_name, source_tag_rule):
    """Build the source tag that identifies this file's rows in the target table.

    Example: derive_source_tag("FY2026_Forecast_Q2.xlsx", "^(FY\\d{4})_Forecast_(Q[1-4])") -> "FY2026_Q2"
             derive_source_tag("Price_List.xlsx", "") -> "Price_List"
    """
    # Step 1: no rule means the file name without its extension.
    if not source_tag_rule:
        return re.sub(r"\.xlsx$", "", file_name, flags=re.IGNORECASE)
    # Step 2: the rule must match and capture something.
    match = re.search(source_tag_rule, file_name, re.IGNORECASE)
    if match is None or not match.groups():
        raise ValueError("Source tag rule '{}' does not capture anything in '{}'".format(source_tag_rule, file_name))
    # Step 3: join the captured parts.
    return "_".join(match.groups())

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 3. Read the sheet as text
# Every cell is read as a string. Empty cells become `""`, the way SAP-shaped Bronze tables hold blanks.
# Column names are only made Delta-safe; nothing else changes. Typing and unpivoting happen in Silver / Gold.

# CELL ********************

def clean_column_name(name, position):
    """Make one header Delta-safe; a missing header gets a positional name.

    Example: clean_column_name("Cost Center", 1) -> "Cost_Center"; clean_column_name("Unnamed: 4", 5) -> "column_5"
    """
    text = str(name).strip()
    # Step 1: pandas names an empty header "Unnamed: n".
    if text == "" or text.startswith("Unnamed:"):
        return "column_{}".format(position)
    # Step 2: replace each character Delta cannot hold.
    for character in INVALID_NAME_CHARACTERS:
        text = text.replace(character, "_")
    return text


def clean_column_names(names):
    """Clean every header, keeping the order of the sheet.

    Example: ["Year", "Cost Center", "Value.1"] -> ["Year", "Cost_Center", "Value_1"]
    """
    cleaned = []
    for position, name in enumerate(names, start=1):
        cleaned.append(clean_column_name(name, position))
    return cleaned


def drop_blank_rows(pdf):
    """Remove rows where every cell is empty (Excel often keeps formatted but empty rows).

    Example: rows ["A", "1"], ["", ""] -> only ["A", "1"] stays.
    """
    has_value = (pdf != "").any(axis=1)
    return pdf[has_value].reset_index(drop=True)


def read_sheet_as_text(path, sheet_name, header_row):
    """Read one worksheet into pandas with every value as a string and blanks as "".

    Example: a cell holding the number 1250 comes back as "1250"; "0000100023" keeps its zeros.
    """
    # Step 1: read with dtype=str so nothing is converted to a number or a date type.
    pdf = pd.read_excel(path, sheet_name=sheet_name, header=header_row - 1, dtype=str, engine="openpyxl")
    # Step 2: empty cells become blank strings, not NULL.
    pdf = pdf.fillna("")
    # Step 3: Delta-safe column names, same order as the sheet.
    pdf.columns = clean_column_names(pdf.columns)
    # Step 4: drop rows with no value at all.
    return drop_blank_rows(pdf)


def to_text_dataframe(spark, pdf):
    """Turn the pandas frame into a Spark DataFrame whose columns are all StringType.

    Example: columns ["Year", "Amount"] -> schema Year STRING, Amount STRING.
    """
    schema = StructType([StructField(name, StringType(), True) for name in pdf.columns])
    rows = pdf.values.tolist()
    return spark.createDataFrame(rows, schema)


def add_lineage(df, source_file, source_tag, loaded_at):
    """Add the three lineage columns at the end of the table.

    Example: add_lineage(df, "FY2026_Budget.xlsx", "FY2026", "2026-01-15T06:00:00Z")
             -> every row gets _source_file, _source_tag, _loaded_at.
    """
    return (
        df.withColumn(SOURCE_FILE_COLUMN, F.lit(source_file))
        .withColumn(SOURCE_TAG_COLUMN, F.lit(source_tag))
        .withColumn(LOADED_AT_COLUMN, F.lit(loaded_at))
    )

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 4. Write action
# The action is computed first (plain data, easy to test), then applied to a table object with four operations:
# `exists`, `delete(condition)`, `append(df)`, `overwrite(df)`. In Fabric that object is a Delta table.

# CELL ********************

def sql_literal(value):
    """Quote a value for a SQL condition, doubling single quotes.

    Example: sql_literal("FY2026") -> "'FY2026'"; sql_literal("O'Brien") -> "'O''Brien'"
    """
    return "'" + str(value).replace("'", "''") + "'"


def build_write_action(load_mode, source_tag):
    """Describe how the new rows go into the target table.

    Example: build_write_action("REPLACE", "FY2026") -> {"mode": "REPLACE", "delete_condition": "_source_tag = 'FY2026'"}
             build_write_action("FULL", "Price_List") -> {"mode": "FULL", "delete_condition": None}
    """
    if load_mode == "REPLACE":
        condition = "{} = {}".format(SOURCE_TAG_COLUMN, sql_literal(source_tag))
        return {"mode": "REPLACE", "delete_condition": condition}
    if load_mode == "FULL":
        return {"mode": "FULL", "delete_condition": None}
    raise ValueError("Unknown load mode '{}'; expected one of {}".format(load_mode, LOAD_MODES))


def apply_write_action(table, df, action):
    """Run the write action against a table object.

    Example: REPLACE on a table holding FY2025 and FY2026 rows, loading FY2026 again
             -> FY2026 rows deleted, new FY2026 rows appended, FY2025 untouched.
    """
    # FULL: the file is the whole table.
    if action["mode"] == "FULL":
        table.overwrite(df)
        return
    # REPLACE: remove this file's earlier rows (if the table exists yet), then append.
    if table.exists():
        table.delete(action["delete_condition"])
    table.append(df)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 5. Load one file and report the result
# Any error becomes a `failed` result with its message, so the caller decides what to do with it.

# CELL ********************

def utc_now_text():
    """Current UTC time as ISO text, for the _loaded_at column.

    Example: "2026-01-15T06:00:00Z"
    """
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def loaded_result(config, file_name, source_tag, row_count):
    """Result of a file that loaded.

    Example: {"status": "loaded", "file_key": "budget", "file_name": "FY2026_Budget.xlsx", "rows": 12, ...}
    """
    return {
        "status": "loaded",
        "file_key": config["file_key"],
        "file_name": file_name,
        "source_tag": source_tag,
        "target_table": config["target_table"],
        "load_mode": config["load_mode"],
        "rows": row_count,
        "error": None,
    }


def failed_result(config, file_name, error):
    """Result of a file that failed; the error keeps its type and message.

    Example: {"status": "failed", "file_key": "forecast", "error": "ValueError: Worksheet named 'Forecast' not found"}
    """
    return {
        "status": "failed",
        "file_key": config.get("file_key"),
        "file_name": file_name,
        "source_tag": None,
        "target_table": config.get("target_table"),
        "load_mode": config.get("load_mode"),
        "rows": 0,
        "error": "{}: {}".format(type(error).__name__, error),
    }


def load_file(spark, config, entries, catalog, loaded_at):
    """Load the newest matching file of one control row into its Bronze table.

    entries: the folder listing, [{"name", "path", "modified"}, ...]
    catalog: an object whose get(table_name) returns a table with exists/delete/append/overwrite.

    Example: load_file(spark, budget_config, entries, catalog, "2026-01-15T06:00:00Z")
             -> {"status": "loaded", "file_name": "FY2026_Budget.xlsx", "source_tag": "FY2026", ...}
    """
    file_name = None
    try:
        # Step 1: check the control row before touching any file.
        validate_config(config)
        # Step 2: pick the file and its source tag.
        entry = pick_newest_match(entries, config["file_name_pattern"])
        file_name = entry["name"]
        source_tag = derive_source_tag(file_name, config["source_tag_rule"])
        # Step 3: read it raw, as text, and add lineage.
        pdf = read_sheet_as_text(entry["path"], config["sheet_name"], config["header_row"])
        df = add_lineage(to_text_dataframe(spark, pdf), file_name, source_tag, loaded_at)
        # Step 4: write it the registered way.
        action = build_write_action(config["load_mode"], source_tag)
        apply_write_action(catalog.get(config["target_table"]), df, action)
        return loaded_result(config, file_name, source_tag, len(pdf.index))
    except Exception as error:  # one bad file must never stop the caller
        return failed_result(config, file_name, error)


def result_to_json(result):
    """The notebook exit value: the result as one JSON line.

    Example: result_to_json({"status": "loaded", ...}) -> '{"status": "loaded", ...}'
    """
    return json.dumps(result, sort_keys=True)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Fabric: lakehouse folder listing and Delta tables
# The default lakehouse `lh_bronze` is mounted at `/lakehouse/default`, so pandas reads the file from the mount path.

# CELL ********************

# fabric-only
from delta.tables import DeltaTable


def list_lakehouse_folder(folder):
    """List the files of a lakehouse folder as entries {"name", "path", "modified"}."""
    entries = []
    for info in notebookutils.fs.ls(folder):
        if info.isFile:
            entries.append({
                "name": info.name,
                "path": "/lakehouse/default/" + folder + "/" + info.name,
                "modified": info.modifyTime,
            })
    return entries


class DeltaBronzeTable:
    """A Bronze Delta table with the four operations apply_write_action needs."""

    def __init__(self, spark, name):
        self.spark = spark
        self.name = name

    def exists(self):
        return self.spark.catalog.tableExists(self.name)

    def delete(self, condition):
        DeltaTable.forName(self.spark, self.name).delete(condition)

    def append(self, df):
        # mergeSchema: a new column in next year's file is added, older rows get NULL there.
        df.write.format("delta").mode("append").option("mergeSchema", "true").saveAsTable(self.name)

    def overwrite(self, df):
        df.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(self.name)


class DeltaCatalog:
    """Hands out DeltaBronzeTable objects by name."""

    def __init__(self, spark):
        self.spark = spark

    def get(self, name):
        return DeltaBronzeTable(self.spark, name)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Run
# A failed file raises with its JSON result as the message: the pipeline's failure branch logs it and the other files
# of the load group carry on.

# CELL ********************

# fabric-only
config = config_from_parameters(file_key, folder_path, file_name_pattern, sheet_name, header_row,
                                target_table, load_mode, source_tag_rule)
entries = list_lakehouse_folder(join_folder(files_root, folder_path))
result = load_file(spark, config, entries, DeltaCatalog(spark), utc_now_text())
result_json = result_to_json(result)
print(result_json)

if result["status"] == "failed":
    raise RuntimeError(result_json)

notebookutils.notebook.exit(result_json)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
