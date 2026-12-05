"""The figure guard: no speed-up is reported unless the rows and figures before and after are equal."""

from conftest import EXPORTS, RESULTS
from perf_check import compare_runs
from perf_check.figure_guard import compare_result_rows, read_result_rows, same_value

KEY = ["material", "plant"]


def rows(*lines):
    """Tiny result rows: material, plant, value."""
    return [{"material": m, "plant": p, "value": v} for m, p, v in lines]


def test_equal_rows_in_another_order_pass():
    check = compare_result_rows(read_result_rows(RESULTS / "matrix_before.csv"),
                                read_result_rows(RESULTS / "matrix_after.csv"), KEY)
    assert check.equal, check.problems
    assert check.rows_before == check.rows_after == 10


def test_one_changed_figure_fails():
    check = compare_result_rows(read_result_rows(RESULTS / "matrix_before.csv"),
                                read_result_rows(RESULTS / "matrix_after_wrong.csv"), KEY)
    assert not check.equal
    assert len(check.problems) == 2
    assert any("moving_price_local: before '11.00', after '10.5'" in problem for problem in check.problems)


def test_blank_against_zero_is_a_difference():
    # In DAX a blank and a 0 behave differently: a blank row disappears from a visual, a 0 row shows
    assert not same_value("", "0", 0.005)
    check = compare_result_rows(rows(("M1", "PL01", "")), rows(("M1", "PL01", "0")), KEY)
    assert not check.equal


def test_rounding_inside_the_tolerance_passes():
    assert same_value("0.2177", "0.21770004", 0.005)
    assert same_value("1,250.00", "1250", 0.005)
    assert not same_value("100.00", "100.01", 0.005)


def test_a_lost_row_fails():
    check = compare_result_rows(rows(("M1", "PL01", "5"), ("M2", "PL01", "7")), rows(("M1", "PL01", "5")), KEY)
    assert not check.equal
    assert check.problems == ["row ('M2', 'PL01') is missing after the change"]


def test_a_new_row_fails():
    check = compare_result_rows(rows(("M1", "PL01", "5")), rows(("M1", "PL01", "5"), ("M3", "PL02", "1")), KEY)
    assert check.problems == ["row ('M3', 'PL02') is new after the change"]


def test_a_key_twice_fails():
    check = compare_result_rows(rows(("M1", "PL01", "5"), ("M1", "PL01", "5")), rows(("M1", "PL01", "5")), KEY)
    assert not check.equal
    assert "before: key ('M1', 'PL01') appears twice" in check.problems


def test_other_columns_fail():
    after = [{"material": "M1", "plant": "PL01", "amount": "5"}]
    check = compare_result_rows(rows(("M1", "PL01", "5")), after, KEY)
    assert not check.equal and check.problems[0].startswith("columns differ")


def run_tool(capsys, after_rows):
    """Run the command line tool on the fake exports; return (exit code, printed report)."""
    code = compare_runs.main([
        "--before", str(EXPORTS / "before_run1.json"), str(EXPORTS / "before_run2.json"),
        "--after", str(EXPORTS / "after_run1.json"), str(EXPORTS / "after_run2.json"),
        "--before-rows", str(RESULTS / "matrix_before.csv"), "--after-rows", str(RESULTS / after_rows),
        "--key", "material,plant",
    ])
    return code, capsys.readouterr().out


def test_tool_reports_the_speed_up_when_the_figures_match(capsys):
    code, report = run_tool(capsys, "matrix_after.csv")
    assert code == 0
    assert "Figure check passed: 10 rows before, 10 rows after" in report
    assert "| Inventory by material group | pivotTable | 21.4-23.0 s | 8.2-8.8 s |" in report
    assert "at least 2.4 x" in report
    assert "Warning" not in report


def test_tool_refuses_the_speed_up_when_a_figure_changed(capsys):
    code, report = run_tool(capsys, "matrix_after_wrong.csv")
    assert code == 2
    assert "No speed-up reported" in report
    assert "Speed-up |" not in report and "at least" not in report
    # The timings are still listed, without any claim
    assert "| Inventory by material group | pivotTable | 21.4-23.0 s | 8.2-8.8 s |" in report


def test_tool_refuses_the_speed_up_without_a_figure_check(capsys):
    code = compare_runs.main(["--before", str(EXPORTS / "before_run1.json"), "--after", str(EXPORTS / "after_run1.json")])
    report = capsys.readouterr().out
    assert code == 2
    assert "the figures were not checked" in report


def test_tool_warns_when_the_runs_are_not_at_the_same_moment(capsys):
    code = compare_runs.main([
        "--before", str(EXPORTS / "before_run1.json"), "--after", str(EXPORTS / "after_next_day.json"),
        "--before-rows", str(RESULTS / "matrix_before.csv"), "--after-rows", str(RESULTS / "matrix_after.csv"),
        "--key", "material,plant"])
    report = capsys.readouterr().out
    assert code == 0
    assert "not taken at the same moment" in report
