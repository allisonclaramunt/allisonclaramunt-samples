"""Platform linter: checks a workspace export against the rules marked "automated" in standards/architecture_rules.md.

Usage (from the project folder):
    python tools/lint_platform.py fixtures/workspace_clean

A workspace export holds two folders:
    fabric/   items in Fabric git format (<name>.<Type>/.platform plus the item files)
    config/   a CSV export of the control tables: load_table.csv, gold_table.csv, dq_check.csv

Each finding names the rule ID, the file and the line:
    LAY-01 config/load_table.csv:4 KNA1 (SYS_A) has a row filter: LAND1 = 'DE'
Exit code 1 when any finding exists.
"""

import csv
import json
import re
import sys
from collections import namedtuple
from pathlib import Path

Finding = namedtuple("Finding", ["rule_id", "file", "line", "message"])

# The automated rules and what this linter checks for each one
AUTOMATED_RULES = {
    "NAM-01": "item names: type prefix, lowercase snake case, display name equals folder name",
    "DEP-01": "no GUID in an item file except all-zero placeholders",
    "LAY-01": "no row filter in the Bronze load config",
    "DQ-01": "every active Gold table has at least one active DQ check",
    "LAY-04": "no calculated columns in TMDL",
    "CFG-02": "each source table has exactly one owner pipeline",
}

PREFIX_BY_TYPE = {"Notebook": "nb_", "DataPipeline": "pl_", "SemanticModel": "sm_", "Lakehouse": "lh_"}

# Notebooks and pipelines need a verb and a thing (nb_load_sales); models and lakehouses one word is enough (sm_sales)
TWO_WORDS = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+){2,}$")
ONE_WORD = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)+$")
MIN_WORDS_BY_TYPE = {"Notebook": TWO_WORDS, "DataPipeline": TWO_WORDS, "SemanticModel": ONE_WORD, "Lakehouse": ONE_WORD}

GUID = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
PLACEHOLDER_PREFIX = "00000000-0000-0000-0000-"

# A TMDL column line: the name (quoted or bare), then "=" only when it is a calculated column
TMDL_COLUMN = re.compile(r"^\s*column\s+('(?:[^']|'')*'|[^\s=]+)\s*(=)?")


# ---------------------------------------------------------------------------
# Reading the export
# ---------------------------------------------------------------------------

def list_item_folders(fabric_dir):
    """Item folders (name.Type with a .platform file), sorted.

    Example: list_item_folders("fixtures/workspace_clean/fabric") -> [.../nb_build_sales_order.Notebook, ...]
    """
    folders = []
    for path in sorted(Path(fabric_dir).iterdir()):
        if path.is_dir() and (path / ".platform").is_file():
            folders.append(path)
    return folders


def split_item_folder(folder):
    """Folder name split into (name, type).

    Example: split_item_folder(Path("nb_load_sales.Notebook")) -> ("nb_load_sales", "Notebook")
    """
    name, _, item_type = Path(folder).name.rpartition(".")
    return name, item_type


def read_platform(folder):
    """The parsed .platform file of an item. Example: read_platform(folder)["metadata"]["displayName"]."""
    return json.loads((Path(folder) / ".platform").read_text(encoding="utf-8"))


def line_of(text, needle):
    """First line number (from 1) holding the needle, or 1 when it is not there.

    Example: line_of('{\\n  "displayName": "x"\\n}', '"displayName"') -> 2
    """
    for number, line in enumerate(text.splitlines(), start=1):
        if needle in line:
            return number
    return 1


def read_config_rows(path):
    """Rows of a control-table CSV as dicts, each with the file line it starts on under "_line" (the header is line 1).

    Example: read_config_rows("config/load_table.csv")[0]["_line"] -> 2
    """
    rows = []
    with open(str(path), newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        # line_num counts lines read so far, so a row starts one line after the previous row ended
        previous_end = 1
        for row in reader:
            row["_line"] = previous_end + 1
            previous_end = reader.line_num
            rows.append(row)
    return rows


def is_active(row):
    """True when the row's is_active flag is 1. Example: is_active({"is_active": "1"}) -> True."""
    return row.get("is_active", "").strip() == "1"


def relative(path, root):
    """Path relative to the workspace root, with forward slashes. Example: "fabric/pl_load_sales.DataPipeline/.platform"."""
    return Path(path).relative_to(root).as_posix()


# ---------------------------------------------------------------------------
# NAM-01 item naming
# ---------------------------------------------------------------------------

def name_problems(name, item_type):
    """Problems of one item name as messages; empty when the name is fine.

    Example: name_problems("nb_load_sales", "Notebook") -> []
             name_problems("pl_sales", "DataPipeline") -> ["'pl_sales' must be lowercase snake case shaped pl_<verb>_<thing>"]
    """
    # Step 1: only known item types
    prefix = PREFIX_BY_TYPE.get(item_type)
    if prefix is None:
        return ["'%s' has an item type without a naming rule: %s" % (name, item_type)]
    problems = []
    # Step 2: the prefix of the type
    if not name.startswith(prefix):
        problems.append("'%s' must start with '%s' (type %s)" % (name, prefix, item_type))
    # Step 3: lowercase snake case with enough words
    if not MIN_WORDS_BY_TYPE[item_type].match(name):
        problems.append("'%s' must be lowercase snake case shaped %s" % (name, words_hint(item_type)))
    return problems


def words_hint(item_type):
    """The expected shape for a type. Example: words_hint("Notebook") -> "nb_<verb>_<thing>"."""
    if MIN_WORDS_BY_TYPE[item_type] is TWO_WORDS:
        return PREFIX_BY_TYPE[item_type] + "<verb>_<thing>"
    return PREFIX_BY_TYPE[item_type] + "<name>"


def check_item_names(root):
    """NAM-01 findings for every item folder of the export.

    Example: check_item_names(Path("fixtures/workspace_clean")) -> []
    """
    findings = []
    for folder in list_item_folders(root / "fabric"):
        name, item_type = split_item_folder(folder)
        platform_file = folder / ".platform"
        text = platform_file.read_text(encoding="utf-8")
        line = line_of(text, '"displayName"')
        # Step 1: the folder name follows the naming rule
        for problem in name_problems(name, item_type):
            findings.append(Finding("NAM-01", relative(platform_file, root), line, problem))
        # Step 2: the display name equals the folder name
        display_name = read_platform(folder)["metadata"]["displayName"]
        if display_name != name:
            message = "displayName '%s' differs from folder name '%s'" % (display_name, name)
            findings.append(Finding("NAM-01", relative(platform_file, root), line, message))
    return findings


# ---------------------------------------------------------------------------
# DEP-01 no environment IDs inside items
# ---------------------------------------------------------------------------

def is_placeholder_guid(value):
    """True for an all-zero placeholder: the first four blocks are zero, the last block is a counter.

    Example: is_placeholder_guid("00000000-0000-0000-0000-000000011001") -> True
             is_placeholder_guid("00000000-0000-0000-0000-000000000000") -> True
    """
    return value.lower().startswith(PLACEHOLDER_PREFIX)


def find_guids(text):
    """(line number, GUID) for every GUID in a text, in order.

    Example: find_guids('a\\n"id": "00000000-0000-0000-0000-000000000000"') -> [(2, "00000000-0000-0000-0000-000000000000")]
    """
    found = []
    for number, line in enumerate(text.splitlines(), start=1):
        for match in GUID.finditer(line):
            found.append((number, match.group(0)))
    return found


def item_files(folder):
    """Every file of an item, sorted. Example: item_files(folder) -> [.platform, notebook-content.py]."""
    return sorted(path for path in Path(folder).rglob("*") if path.is_file())


def check_hardcoded_ids(root):
    """DEP-01 findings: GUIDs in item files that are not all-zero placeholders.

    Example: check_hardcoded_ids(Path("fixtures/workspace_clean")) -> []
    """
    findings = []
    for folder in list_item_folders(root / "fabric"):
        for path in item_files(folder):
            text = path.read_text(encoding="utf-8")
            for number, guid in find_guids(text):
                if not is_placeholder_guid(guid):
                    message = "hard-coded ID %s: use an all-zero placeholder and a deployment parameter" % guid
                    findings.append(Finding("DEP-01", relative(path, root), number, message))
    return findings


# ---------------------------------------------------------------------------
# LAY-04 no calculated columns in TMDL
# ---------------------------------------------------------------------------

def calculated_column_name(line):
    """The column name when a TMDL line declares a calculated column, otherwise None.

    Example: calculated_column_name("    column margin = [net_amount] - [cost_amount]") -> "margin"
             calculated_column_name("    column net_amount") -> None
             calculated_column_name("    measure 'Net Amount' = SUM(x[y])") -> None
    """
    match = TMDL_COLUMN.match(line)
    if match is None or match.group(2) is None:
        return None
    return match.group(1)


def model_tmdl_files(root):
    """Every .tmdl file of every semantic model in the export, sorted."""
    files = []
    for folder in list_item_folders(root / "fabric"):
        _, item_type = split_item_folder(folder)
        if item_type == "SemanticModel":
            files.extend(sorted(folder.rglob("*.tmdl")))
    return files


def check_calculated_columns(root):
    """LAY-04 findings: one per calculated column, at its line.

    Example: check_calculated_columns(Path("fixtures/workspace_clean")) -> []
    """
    findings = []
    for path in model_tmdl_files(root):
        lines = path.read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines, start=1):
            name = calculated_column_name(line)
            if name is not None:
                message = "calculated column %s: build it in the Gold table instead" % name
                findings.append(Finding("LAY-04", relative(path, root), number, message))
    return findings


# ---------------------------------------------------------------------------
# LAY-01 Bronze without row filters
# ---------------------------------------------------------------------------

def check_bronze_row_filters(root):
    """LAY-01 findings: load control rows with a row filter (active or not: an inactive row can be switched on).

    Example: a row {"source_table": "KNA1", "row_filter": "LAND1 = 'DE'"} gives one finding.
    """
    path = root / "config" / "load_table.csv"
    findings = []
    for row in read_config_rows(path):
        row_filter = row.get("row_filter", "").strip()
        if row_filter != "":
            message = "%s (%s) has a row filter: %s" % (row["source_table"], row["source_system"], row_filter)
            findings.append(Finding("LAY-01", relative(path, root), row["_line"], message))
    return findings


# ---------------------------------------------------------------------------
# DQ-01 every Gold table has a registered DQ check
# ---------------------------------------------------------------------------

def tables_with_active_checks(dq_rows):
    """Lowercase names of the tables with at least one active check.

    Example: tables_with_active_checks([{"target_table": "Fact_Sales", "is_active": "1"}]) -> {"fact_sales"}
    """
    tables = set()
    for row in dq_rows:
        if is_active(row):
            tables.add(row["target_table"].strip().lower())
    return tables


def check_gold_dq_coverage(root):
    """DQ-01 findings: active Gold tables with no active DQ check, at their line in gold_table.csv."""
    gold_path = root / "config" / "gold_table.csv"
    covered = tables_with_active_checks(read_config_rows(root / "config" / "dq_check.csv"))
    findings = []
    for row in read_config_rows(gold_path):
        table = row["table_name"].strip().lower()
        if is_active(row) and table not in covered:
            message = "Gold table %s has no active DQ check in dq_check.csv" % row["table_name"]
            findings.append(Finding("DQ-01", relative(gold_path, root), row["_line"], message))
    return findings


# ---------------------------------------------------------------------------
# CFG-02 one owner pipeline per source table
# ---------------------------------------------------------------------------

def group_by_source_table(rows):
    """Active rows grouped by (source_system, source_table), in file order.

    Example: group_by_source_table(rows)[("SYS_A", "VBAP")] -> [row on line 5, row on line 9]
    """
    groups = {}
    for row in rows:
        if not is_active(row):
            continue
        key = (row["source_system"].strip().upper(), row["source_table"].strip().upper())
        groups.setdefault(key, []).append(row)
    return groups


def owners_of(rows):
    """Distinct non-blank owner pipelines of some rows, in order of appearance.

    Example: owners_of([{"owner_pipeline": "pl_a"}, {"owner_pipeline": ""}]) -> ["pl_a"]
    """
    owners = []
    for row in rows:
        owner = row.get("owner_pipeline", "").strip()
        if owner != "" and owner not in owners:
            owners.append(owner)
    return owners


def check_source_owners(root):
    """CFG-02 findings: source tables with no owner, or with more than one, at the first row of the table."""
    path = root / "config" / "load_table.csv"
    findings = []
    for (system, table), rows in group_by_source_table(read_config_rows(path)).items():
        owners = owners_of(rows)
        # Step 1: no owner at all
        if len(owners) == 0:
            message = "%s (%s) has no owner pipeline" % (table, system)
            findings.append(Finding("CFG-02", relative(path, root), rows[0]["_line"], message))
        # Step 2: more than one owner
        if len(owners) > 1:
            message = "%s (%s) has %d owner pipelines: %s" % (table, system, len(owners), ", ".join(owners))
            findings.append(Finding("CFG-02", relative(path, root), rows[0]["_line"], message))
    return findings


# ---------------------------------------------------------------------------
# Run all checks
# ---------------------------------------------------------------------------

CHECKS = [
    check_item_names,
    check_hardcoded_ids,
    check_calculated_columns,
    check_bronze_row_filters,
    check_gold_dq_coverage,
    check_source_owners,
]


def lint_workspace(workspace_dir):
    """All findings of a workspace export, sorted by file, line and rule.

    Example: lint_workspace("fixtures/workspace_clean") -> []
    """
    root = Path(workspace_dir).resolve()
    findings = []
    for check in CHECKS:
        findings.extend(check(root))
    return sorted(findings, key=lambda finding: (finding.file, finding.line, finding.rule_id))


def format_finding(finding):
    """One report line. Example: "LAY-01 config/load_table.csv:4 KNA1 (SYS_A) has a row filter: LAND1 = 'DE'"."""
    return "%s %s:%d %s" % (finding.rule_id, finding.file, finding.line, finding.message)


def main(argv=None):
    """Print the findings and a total; return 1 when there is any finding."""
    if argv is None:
        argv = sys.argv[1:]
    findings = lint_workspace(argv[0])
    for finding in findings:
        print(format_finding(finding))
    print("Findings: %d" % len(findings))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
