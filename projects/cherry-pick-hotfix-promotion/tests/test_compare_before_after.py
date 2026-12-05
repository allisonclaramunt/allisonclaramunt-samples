"""compare_before_after.py: a clean hotfix passes, and each of the four planted faults is found by its own rule."""

import copy

import pytest

from hotfix_test_support import load_project_module


@pytest.fixture(scope="module")
def compare():
    return load_project_module("checks/compare_before_after.py")


@pytest.fixture(scope="module")
def snapshots(compare):
    """(rules, before, after, reference) from data/."""
    rules = compare.load_rules()
    keys = rules["key_columns"]
    return (rules,
            compare.read_totals(compare.DATA_DIR / "before_totals.csv", keys),
            compare.read_totals(compare.DATA_DIR / "after_totals.csv", keys),
            compare.read_totals(compare.DATA_DIR / "reference_totals.csv", keys))


def failed_checks(compare, before, after, rules, reference=None):
    return sorted({finding.check for finding in compare.failures(compare.compare(before, after, rules, reference))})


def test_the_clean_hotfix_has_no_fail(compare, snapshots):
    rules, before, after, reference = snapshots
    findings = compare.compare(before, after, rules, reference)
    assert compare.failures(findings) == []
    # every corrected closed row was checked by rules 3 to 5, and the open year only shown
    checked = {f.key for f in findings if f.check == "as in the reference"}
    assert checked == {"SYS_B 2024 GROUP", "SYS_B 2024 LOCAL", "SYS_B 2025 GROUP", "SYS_B 2025 LOCAL"}
    assert {f.key for f in findings if f.check == "open period"} == {
        "SYS_A 2026 GROUP", "SYS_A 2026 LOCAL", "SYS_B 2026 GROUP", "SYS_B 2026 LOCAL"}


@pytest.mark.parametrize("name, plant, expected_check", [
    ("not deployed", "plant_not_deployed", "fix arrived"),
    ("an untouched system changed", "plant_untouched_changed", "unchanged columns"),
    ("the fix too small", "plant_fix_too_small", "as in the reference"),
    ("rows lost", "plant_rows_lost", "unchanged columns"),
])
def test_each_planted_fault_is_found(compare, snapshots, name, plant, expected_check):
    rules, before, after, reference = snapshots
    broken = copy.deepcopy(after)
    getattr(compare, plant)(before, broken, rules)
    assert expected_check in failed_checks(compare, before, broken, rules, reference), name


def test_without_a_reference_a_too_small_fix_looks_fine(compare, snapshots):
    """Why the reference run matters: the totals alone cannot tell a half fix from a full one."""
    rules, before, after, _ = snapshots
    broken = copy.deepcopy(after)
    compare.plant_fix_too_small(before, broken, rules)
    assert failed_checks(compare, before, broken, rules) == []


def test_margin_that_does_not_follow_the_fix(compare, snapshots):
    rules, before, after, reference = snapshots
    broken = copy.deepcopy(after)
    broken[("SYS_B", "2024", "GROUP")]["material_margin"] += 500.0
    assert failed_checks(compare, before, broken, rules, reference) == ["follows the fix"]


def test_a_lost_key(compare, snapshots):
    rules, before, after, reference = snapshots
    broken = copy.deepcopy(after)
    del broken[("SYS_A", "2025", "LOCAL")]
    assert failed_checks(compare, before, broken, rules, reference) == ["no key lost"]


def test_self_test_finds_four_of_four(compare, snapshots, capsys):
    rules, before, after, reference = snapshots
    clean, results = compare.self_test(rules, before, after, reference)
    assert clean == 0
    assert [found for _, found in results] == [True, True, True, True]
    assert compare.main(["--self-test"]) == 0
    assert "4 of 4 planted faults found" in capsys.readouterr().out


def test_command_line_on_the_data_files(compare, capsys):
    data = compare.DATA_DIR
    code = compare.main([str(data / "before_totals.csv"), str(data / "after_totals.csv"),
                         "--reference", str(data / "reference_totals.csv")])
    assert code == 0
    assert capsys.readouterr().out.rstrip().endswith("0 FAIL")
    # before compared with itself: the fix never arrived
    assert compare.main([str(data / "before_totals.csv"), str(data / "before_totals.csv")]) == 1
