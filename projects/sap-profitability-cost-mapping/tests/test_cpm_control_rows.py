"""The control rows themselves: the naming rule the fix relies on, coverage of every KPI field,
and the T-SQL seed rows equal to the CSV files the tests use. Plain Python."""

import re

from checks import local_inputs as inputs

SQL = inputs.PROJECT / "sql"


def sql_values(file_name):
    """The tuples of the INSERT ... VALUES block of a seed file, as lists of texts."""
    text = (SQL / file_name).read_text(encoding="utf-8")
    block = text.split("VALUES", 1)[1].split(";", 1)[0]
    return [[part.strip().strip("'") for part in row.split(",")] for row in re.findall(r"\(([^()]*)\)", block)]


def test_every_silver_name_ends_with_its_sap_field():
    for file_name in (inputs.BEFORE_RENAME, inputs.AFTER_RENAME):
        for row in inputs.read_csv_rows(file_name):
            assert row["silver_column"].endswith("_" + row["source_column"]), row


def test_every_kpi_field_has_exactly_one_silver_column_after_the_rename():
    column_map = inputs.read_csv_rows(inputs.AFTER_RENAME)
    for kpi in inputs.read_kpi_rows():
        matches = [c for c in column_map
                   if c["sap_table"] == kpi["sap_table"] and c["silver_column"].split("_")[-1] == kpi["sap_field"]]
        assert len(matches) == 1, kpi


def test_the_rename_changed_long_names_only():
    before = {(r["sap_table"], r["source_column"]): r["silver_column"] for r in inputs.read_csv_rows(inputs.BEFORE_RENAME)}
    after = {(r["sap_table"], r["source_column"]): r["silver_column"] for r in inputs.read_csv_rows(inputs.AFTER_RENAME)}
    assert set(before) == set(after)
    renamed = [key for key in before if before[key] != after[key]]
    assert len(renamed) == 13 and all(table == "CE1OC02" for table, _ in renamed)
    assert all(before[key].split("_")[-1] == after[key].split("_")[-1] for key in before)


def test_sys_b_material_costs_are_the_eleven_agreed_fields():
    fields = [r["sap_field"] for r in inputs.read_kpi_rows()
              if r["kpi_name"] == "material_costs" and r["source_system"] == "SYS_B"]
    assert fields == ["VV%d" % n for n in range(210, 221)]
    assert "VV221" not in fields and "VV270" not in fields


def test_sql_seeds_equal_the_csv_files():
    column_map = [[r["sap_table"], r["source_column"], r["silver_column"]] for r in inputs.read_csv_rows(inputs.AFTER_RENAME)]
    assert sql_values("02_meta_column_map.sql") == column_map
    kpi = [[r["kpi_name"], r["source_system"], r["sap_table"], r["sap_field"], str(r["sign"])] for r in inputs.read_kpi_rows()]
    assert sql_values("03_meta_kpi_field.sql") == kpi
