# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {
# META     "lakehouse": { "default_lakehouse_name": "lh_gold" }
# META   }
# META }

# MARKDOWN ********************

# # nb_reconcile_snapshots
# Proves that a fix changed exactly what it should, and nothing else, by comparing a snapshot of the Gold fact
# taken **before** the run with one taken **after** it.
# 
# - **Column by column:** same columns, same types, same order; totals per system, year and currency type unchanged, except the KPI the fix is about and the margins built on it.
# - **Row by row:** no row lost or added; every row of the other SAP source system identical in every column; in the fixed system only the fixed KPI and its margins move, and the margins move by exactly the change of the KPI.
# - **Formulas on every row after the run:** the KPI equals its SAP fields from the control rows, never empty; the margins add up; raw material never exceeds material.
# - **The check checks itself:** before the real comparison it plants known faults in a copy of the "after" snapshot and must find every one of them. A check that finds nothing on purpose-made faults proves nothing.
# 
# The logic is plain Python (no Spark), so the same functions run here and on a laptop (`checks/compare_snapshots.py`).

# PARAMETERS CELL ********************

action = "compare"
label = "after"
fact_table = "lh_gold.gold.fact_profitability"
snapshot_root = "Files/reconcile"
run_id = "manual"
rule_json = "{}"
kpi_fields_json = "[]"

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

import copy
import csv
import json
import os

NUMERIC_TYPES = ("decimal", "double", "float", "int", "bigint")
PLANTED_FAULTS = ["not_deployed", "other_system_changed", "cost_too_small", "rows_lost", "column_dropped"]

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## A snapshot
# `{"columns": [(name, type), ...], "rows": {key: {column: value}}}`. The key is the business key of a line item.
# Amounts are floats; empty stays None.

# CELL ********************

def is_numeric(column_type):
    """True for amount and number types. Example: is_numeric("decimal(17,2)") -> True; is_numeric("string") -> False"""
    return column_type.split("(")[0] in NUMERIC_TYPES


def typed_value(text, column_type):
    """A CSV text as a Python value: numbers as float, blank as None.

    Example: typed_value("12.50", "decimal(17,2)") -> 12.5; typed_value("", "decimal(17,2)") -> None
    """
    if text is None or str(text) == "":
        return None
    if is_numeric(column_type):
        return float(text)
    return str(text)


def make_snapshot(columns, records, key_columns):
    """A snapshot from a column list and row dicts.

    Example: make_snapshot([("source_system", "string"), ...], [{"source_system": "SYS_A", ...}], ["source_system", ...])
    """
    types = dict(columns)
    rows = {}
    for record in records:
        row = {name: typed_value(record.get(name), types[name]) for name, _ in columns}
        rows[tuple(str(record[k]) for k in key_columns)] = row
    return {"columns": list(columns), "rows": rows}


def write_snapshot_csv(folder, snapshot):
    """columns.csv and rows.csv in a folder. Example: write_snapshot_csv("data/snapshots/before", snap)"""
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "columns.csv"), "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["column_name", "column_type"])
        writer.writerows(snapshot["columns"])
    names = [name for name, _ in snapshot["columns"]]
    with open(os.path.join(folder, "rows.csv"), "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(names)
        for key in sorted(snapshot["rows"]):
            writer.writerow([_csv_text(snapshot["rows"][key][name], kind) for name, kind in snapshot["columns"]])


def read_snapshot_csv(folder, key_columns):
    """The snapshot written by write_snapshot_csv. Example: read_snapshot_csv("data/snapshots/after", keys)"""
    with open(os.path.join(folder, "columns.csv"), newline="", encoding="utf-8") as handle:
        columns = [(row["column_name"], row["column_type"]) for row in csv.DictReader(handle)]
    with open(os.path.join(folder, "rows.csv"), newline="", encoding="utf-8") as handle:
        records = list(csv.DictReader(handle))
    return make_snapshot(columns, records, key_columns)


def _csv_text(value, column_type):
    """None -> "", an int column -> "2025", an amount -> "12.50", text unchanged."""
    if value is None:
        return ""
    if column_type in ("int", "bigint"):
        return str(int(value))
    if isinstance(value, float):
        return "%.2f" % value
    return str(value)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Findings
# Each check returns findings: `("FAIL" | "OK" | "INFO", check name, detail)`. Only FAIL counts.

# CELL ********************

def finding(ok, check, detail):
    """One finding. Example: finding(False, "rows", "1 row lost") -> ("FAIL", "rows", "1 row lost")"""
    return ("OK" if ok else "FAIL", check, detail)


def count_fails(findings):
    """How many findings are FAIL. Example: count_fails([("OK", "a", ""), ("FAIL", "b", "")]) -> 1"""
    return sum(1 for level, _, _ in findings if level == "FAIL")


def same_amount(a, b, tolerance):
    """Equal within the tolerance; None counts as 0. Example: same_amount(1.0, 1.004, 0.005) -> True"""
    return abs((a or 0.0) - (b or 0.0)) <= tolerance


def same_value(a, b, column_type, tolerance):
    """Numbers within the tolerance, texts exactly."""
    if is_numeric(column_type):
        return same_amount(a, b, tolerance)
    return a == b

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Column by column
# The schema must not move, and the totals per system, fiscal year and currency type must not move either,
# except the fixed KPI and the margins built on it, in the fixed system.

# CELL ********************

def compare_schema(before, after):
    """Same column names, types and order."""
    if before["columns"] == after["columns"]:
        return [finding(True, "schema", "%d columns, same names, types and order" % len(after["columns"]))]
    lost = [name for name, _ in before["columns"] if name not in dict(after["columns"])]
    added = [name for name, _ in after["columns"] if name not in dict(before["columns"])]
    return [finding(False, "schema", "columns lost %s, added %s, or types / order changed" % (lost, added))]


def key_text(value):
    """A group key value as text; whole numbers without decimals. Example: key_text(2025.0) -> "2025" """
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def totals(snapshot, rule):
    """Sum of every numeric column per (system, fiscal year, currency type), plus the row count."""
    groups = {}
    numeric = [name for name, kind in snapshot["columns"] if is_numeric(kind) and name not in rule["group_columns"]]
    for row in snapshot["rows"].values():
        key = tuple(key_text(row.get(name)) for name in rule["group_columns"])
        group = groups.setdefault(key, {"row_count": 0.0})
        group["row_count"] += 1
        for name in numeric:
            group[name] = group.get(name, 0.0) + (row.get(name) or 0.0)
    return groups


def compare_totals(before, after, rule):
    """Closed years: unchanged totals, except the fixed KPI and its margins in the fixed system, whose KPI must move."""
    findings = []
    may_move = [rule["fixed_kpi"]] + rule["margin_columns"]
    before_totals, after_totals = totals(before, rule), totals(after, rule)
    tolerance = rule["total_tolerance"]
    for key in sorted(before_totals):
        system, year = key[0], key[1]
        if year == str(rule["open_year"]):
            findings.append(("INFO", "totals", "%s: open year, not compared" % " ".join(key)))
            continue
        b, a = before_totals[key], after_totals.get(key, {})
        fixed_system = system in rule["fixed_systems"]
        frozen = [name for name in b if not (fixed_system and name in may_move)]
        moved = [name for name in frozen if not same_amount(b[name], a.get(name), tolerance)]
        findings.append(finding(not moved, "totals", "%s: unchanged columns%s" % (" ".join(key), _list(moved))))
        if fixed_system:
            kpi = rule["fixed_kpi"]
            changed = not same_amount(b.get(kpi), a.get(kpi), tolerance)
            findings.append(finding(changed, "totals", "%s: %s %.2f -> %.2f" % (" ".join(key), kpi, b.get(kpi, 0.0), a.get(kpi, 0.0))))
    return findings


def _list(names):
    return "" if not names else ": moved " + ", ".join(names)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Row by row
# Same keys before and after. A row of the other SAP source system must be identical in every column.
# A row of the fixed system may change only in the fixed KPI and the margins, and each margin by exactly the KPI's change.

# CELL ********************

def compare_keys(before, after, rule):
    """No row lost and no row added in a closed year."""
    closed = lambda keys, snap: [k for k in keys if snap["rows"][k]["fiscal_year"] != float(rule["open_year"])]
    lost = closed(set(before["rows"]) - set(after["rows"]), before)
    added = closed(set(after["rows"]) - set(before["rows"]), after)
    detail = "%d rows before, %d after; lost %d, added %d" % (len(before["rows"]), len(after["rows"]), len(lost), len(added))
    return [finding(not lost and not added, "rows", detail + ("" if not lost else ", first lost %s" % (sorted(lost)[0],)))]


def compare_rows(before, after, rule):
    """Every common row: frozen columns identical; margins move by exactly the change of the fixed KPI."""
    types = dict(after["columns"])
    kpi, margins, tolerance = rule["fixed_kpi"], rule["margin_columns"], rule["row_tolerance"]
    frozen_breaks, margin_breaks = [], []
    for key in sorted(set(before["rows"]) & set(after["rows"])):
        b, a = before["rows"][key], after["rows"][key]
        fixed_system = b["source_system"] in rule["fixed_systems"]
        may_move = [kpi] + margins if fixed_system else []
        for name in types:
            if name in may_move or name not in b:
                continue
            if not same_value(b[name], a.get(name), types[name], tolerance):
                frozen_breaks.append("%s %s" % ("/".join(key), name))
        if fixed_system:
            delta = (a[kpi] or 0.0) - (b[kpi] or 0.0)
            for name in margins:
                if not same_amount((a[name] or 0.0) - (b[name] or 0.0), delta, tolerance):
                    margin_breaks.append("%s %s" % ("/".join(key), name))
    return [
        finding(not frozen_breaks, "rows", "frozen columns identical on every row" + _first(frozen_breaks)),
        finding(not margin_breaks, "rows", "margins move by the change of %s" % kpi + _first(margin_breaks)),
    ]


def _first(breaks):
    return "" if not breaks else ": %d breaks, first %s" % (len(breaks), breaks[0])

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Formulas on every row after the run
# The fixed KPI must equal sign x field over its SAP fields from the control rows (columns found by SAP field code, as in the transformation),
# must never be empty, and the margins must add up.

# CELL ********************

def field_value(row, columns, sap_field):
    """The row's value of one SAP field, found by the code at the end of the column names.

    The Gold fact holds both SAP source systems, so a code can have one column per system
    (components_VV210 for SYS_A, raw_material_other_VV210 for SYS_B); the other SAP system's column is empty on this row.
    Returns 0.0 when every matching column is empty, and None when two columns have a value (ambiguous).
    Example: field_value({"not_set_VV216": 25.0}, [("not_set_VV216", "decimal(17,2)")], "VV216") -> 25.0
    """
    values = [row.get(name) for name, _ in columns if name.split("_")[-1] == sap_field]
    filled = [value for value in values if value is not None]
    if len(filled) > 1:
        return None
    return filled[0] if filled else 0.0


def expected_kpi(row, columns, fields):
    """sign x field over the SAP fields, from the row's own columns; None when a field is ambiguous."""
    total = 0.0
    for sap_field, sign in fields:
        value = field_value(row, columns, sap_field)
        if value is None:
            return None
        total += sign * value
    return total


def fields_of(kpi_rows, kpi_name, source_system):
    """(SAP field, sign) pairs of one KPI in one system. Example: fields_of(rows, "material_costs", "SYS_B") -> [("VV210", -1), ...]"""
    return sorted((r["sap_field"], int(r["sign"])) for r in kpi_rows
                  if r["kpi_name"] == kpi_name and r["source_system"] == source_system)


def check_formulas(after, rule, kpi_rows):
    """On every row after the run: KPI = its fields, never empty; margins add up; |raw| <= |material|."""
    kpi, tolerance = rule["fixed_kpi"], rule["row_tolerance"]
    empty, off, margin_off, raw_bigger = [], [], [], []
    for key, row in sorted(after["rows"].items()):
        name = "/".join(key)
        if row.get(kpi) is None:
            empty.append(name)
            continue
        expected = expected_kpi(row, after["columns"], fields_of(kpi_rows, kpi, row["source_system"]))
        if expected is None or not same_amount(row[kpi], expected, tolerance):
            off.append(name)
        if not _margins_add_up(row, tolerance):
            margin_off.append(name)
        if abs(row.get(rule["raw_kpi"]) or 0.0) > abs(row[kpi]) + tolerance:
            raw_bigger.append(name)
    return [
        finding(not empty, "formulas", "%s never empty" % kpi + _first(empty)),
        finding(not off, "formulas", "%s = its SAP fields on every row" % kpi + _first(off)),
        finding(not margin_off, "formulas", "margins add up on every row" + _first(margin_off)),
        finding(not raw_bigger, "formulas", "raw material never above material" + _first(raw_bigger)),
    ]


def _margins_add_up(row, tolerance):
    """material margin = sales + material; net contribution = margin + production; gross = net + fixed."""
    v = lambda name: row.get(name) or 0.0
    return (same_amount(v("material_margin"), v("ex_factory_sales") + v("material_costs"), tolerance)
            and same_amount(v("net_contribution"), v("material_margin") + v("production_costs"), tolerance)
            and same_amount(v("gross_margin"), v("net_contribution") + v("fixed_production_costs"), tolerance))

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## The whole comparison

# CELL ********************

def reconcile(before, after, rule, kpi_rows):
    """Every check, in order. Example: count_fails(reconcile(before, after, rule, kpi_rows)) -> 0"""
    findings = compare_schema(before, after)
    findings += compare_keys(before, after, rule)
    findings += compare_totals(before, after, rule)
    findings += compare_rows(before, after, rule)
    findings += check_formulas(after, rule, kpi_rows)
    return findings

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## The check checks itself: planted faults
# Each fault is planted in a copy of the real "after" snapshot. The comparison must report at least one FAIL
# for every fault, and none for the real snapshot. Only then is its verdict on the real run worth reading.
# 
# - **not_deployed:** "after" is the "before" again, as if the fix never reached the environment.
# - **other_system_changed:** one amount of the other SAP source system moved.
# - **cost_too_small:** one SAP field left out of the fixed KPI on one row, margins kept consistent.
# - **rows_lost:** one row of a closed year is gone.
# - **column_dropped:** one column is gone from the fact.

# CELL ********************

def first_closed_key(snapshot, rule, fixed):
    """The first row key of a closed year in the fixed SAP system (fixed=True) or in another SAP system (fixed=False)."""
    for key in sorted(snapshot["rows"]):
        row = snapshot["rows"][key]
        in_fixed = row["source_system"] in rule["fixed_systems"]
        if in_fixed == fixed and row["fiscal_year"] != float(rule["open_year"]):
            return key
    raise ValueError("no closed-year row to plant a fault in")


def plant_fault(before, after, rule, kpi_rows, fault):
    """A copy of the "after" snapshot with one known fault in it.

    Example: plant_fault(before, after, rule, kpi_rows, "rows_lost") -> after minus one closed-year row
    """
    planted = copy.deepcopy(after)
    if fault == "not_deployed":
        return copy.deepcopy(before)
    if fault == "other_system_changed":
        key = first_closed_key(planted, rule, fixed=False)
        planted["rows"][key]["ex_factory_sales"] += 10.0
    elif fault == "cost_too_small":
        _drop_one_field(planted, rule, kpi_rows)
    elif fault == "rows_lost":
        del planted["rows"][first_closed_key(planted, rule, fixed=True)]
    elif fault == "column_dropped":
        name = planted["columns"][-1][0]
        planted["columns"] = planted["columns"][:-1]
        for row in planted["rows"].values():
            row.pop(name, None)
    else:
        raise ValueError("unknown fault %s" % fault)
    return planted


def _drop_one_field(planted, rule, kpi_rows):
    """On the first fixed-system row with a value, leave the first non-zero SAP field out of the KPI and its margins."""
    kpi = rule["fixed_kpi"]
    for key in sorted(planted["rows"]):
        row = planted["rows"][key]
        if row["source_system"] not in rule["fixed_systems"]:
            continue
        for sap_field, sign in fields_of(kpi_rows, kpi, row["source_system"]):
            value = field_value(row, planted["columns"], sap_field) or 0.0
            if value:
                for name in [kpi] + rule["margin_columns"]:
                    row[name] -= sign * value
                return
    raise ValueError("no fixed-system row with a value")


def self_test(before, after, rule, kpi_rows):
    """(fault, number of FAIL) for the real snapshot (None) and for every planted fault.

    Passes when the real snapshot has 0 FAIL and every planted fault has at least 1.
    Example: self_test(...) -> [(None, 0), ("not_deployed", 3), ("other_system_changed", 2), ...]
    """
    results = [(None, count_fails(reconcile(before, after, rule, kpi_rows)))]
    for fault in PLANTED_FAULTS:
        planted = plant_fault(before, after, rule, kpi_rows, fault)
        results.append((fault, count_fails(reconcile(before, planted, rule, kpi_rows))))
    return results


def self_test_passed(results):
    """True when the real run has 0 FAIL and every planted fault was caught."""
    real = [fails for fault, fails in results if fault is None]
    planted = [fails for fault, fails in results if fault is not None]
    return real == [0] and all(fails > 0 for fails in planted)


def report(findings):
    """Findings as printable lines, with the FAIL count last."""
    lines = ["%-5s %-9s %s" % finding_row for finding_row in findings]
    lines.append("%d FAIL" % count_fails(findings))
    return lines

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

# fabric-only
# action = "snapshot": store the fact as a snapshot; action = "compare": snapshot "after", self-test, then compare.
from pyspark.sql import functions as F

rule = json.loads(rule_json)
kpi_rows = json.loads(kpi_fields_json)
fact = spark.read.table(fact_table)
columns = [(field.name, field.dataType.simpleString()) for field in fact.schema.fields]
records = [row.asDict() for row in fact.select([F.col(n).cast("string") for n, _ in columns]).collect()]
snapshot = make_snapshot(columns, records, rule["key_columns"])
folder = "/lakehouse/default/%s/%s/%s" % (snapshot_root, run_id, label)
write_snapshot_csv(folder, snapshot)

if action == "compare":
    before = read_snapshot_csv("/lakehouse/default/%s/%s/before" % (snapshot_root, run_id), rule["key_columns"])
    checks = self_test(before, snapshot, rule, kpi_rows)
    findings = reconcile(before, snapshot, rule, kpi_rows)
    print("\n".join(report(findings)))
    if not self_test_passed(checks) or count_fails(findings):
        raise RuntimeError("Reconciliation failed: %d FAIL; self-test %s" % (count_fails(findings), checks))

notebookutils.notebook.exit(json.dumps({"action": action, "rows": len(snapshot["rows"])}))

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
