"""The before/after reconciliation: clean on the real snapshots, and it finds every planted fault.
Plain Python on the committed snapshots in data/snapshots/ (no Spark)."""

import pytest

from checks import local_inputs as inputs
from checks.compare_snapshots import run

BEFORE = inputs.DATA / "snapshots" / "before"
AFTER = inputs.DATA / "snapshots" / "after"


@pytest.fixture(scope="module")
def nb():
    return inputs.find_notebook_loader()(inputs.FABRIC / "nb_reconcile_snapshots.Notebook")


@pytest.fixture(scope="module")
def snapshots(nb, rule):
    return (nb.read_snapshot_csv(str(BEFORE), rule["key_columns"]),
            nb.read_snapshot_csv(str(AFTER), rule["key_columns"]))


def fails_of(findings, check):
    return [detail for level, name, detail in findings if level == "FAIL" and name == check]


def test_the_fix_reconciles_with_zero_fail(nb, snapshots, rule, kpi_rows):
    before, after = snapshots
    findings = nb.reconcile(before, after, rule, kpi_rows)
    assert nb.count_fails(findings) == 0
    assert len(after["rows"]) == len(before["rows"]) == 30
    assert ("OK", "schema", "%d columns, same names, types and order" % len(after["columns"])) in findings


def test_before_the_fix_material_is_zero_on_every_sys_b_row(snapshots):
    before, after = snapshots
    sys_b_before = [row["material_costs"] for row in before["rows"].values() if row["source_system"] == "SYS_B"]
    sys_b_after = [row["material_costs"] for row in after["rows"].values() if row["source_system"] == "SYS_B"]
    assert set(sys_b_before) == {0.0}
    assert sum(1 for v in sys_b_after if v != 0.0) == 14


@pytest.mark.parametrize("fault, check", [
    ("not_deployed", "totals"),
    ("other_system_changed", "rows"),
    ("cost_too_small", "formulas"),
    ("rows_lost", "rows"),
    ("column_dropped", "schema"),
])
def test_each_planted_fault_is_found_by_its_check(nb, snapshots, rule, kpi_rows, fault, check):
    before, after = snapshots
    planted = nb.plant_fault(before, after, rule, kpi_rows, fault)
    findings = nb.reconcile(before, planted, rule, kpi_rows)
    assert fails_of(findings, check), "%s was not found by the %s check" % (fault, check)


def test_planting_never_changes_the_real_snapshot(nb, snapshots, rule, kpi_rows):
    before, after = snapshots
    rows_before = len(after["rows"])
    for fault in nb.PLANTED_FAULTS:
        nb.plant_fault(before, after, rule, kpi_rows, fault)
    assert len(after["rows"]) == rows_before
    assert nb.count_fails(nb.reconcile(before, after, rule, kpi_rows)) == 0


def test_self_test_passes_only_when_every_fault_is_found(nb, snapshots, rule, kpi_rows):
    before, after = snapshots
    results = nb.self_test(before, after, rule, kpi_rows)
    assert results[0] == (None, 0)
    assert [fault for fault, _ in results[1:]] == nb.PLANTED_FAULTS
    assert nb.self_test_passed(results)
    # a blind check (finds nothing) must not pass
    assert not nb.self_test_passed([(None, 0)] + [(fault, 0) for fault in nb.PLANTED_FAULTS])


def test_open_year_is_reported_not_compared(nb, snapshots, rule, kpi_rows):
    before, after = snapshots
    findings = nb.reconcile(before, after, rule, kpi_rows)
    info = [detail for level, _, detail in findings if level == "INFO"]
    assert info and all("open year" in detail for detail in info)


def test_command_line_exit_code(capsys):
    assert run(BEFORE, AFTER) == 0
    output = capsys.readouterr().out
    assert "passed: every planted fault found" in output
    assert output.strip().endswith("0 FAIL")
    # the reverse direction is not a clean fix: SYS_B material would fall back to 0
    assert run(AFTER, BEFORE) == 1
