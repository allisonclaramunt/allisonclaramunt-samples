"""The check runner: broken checks become "error" without stopping the rest, results have one shape, and the
summary counts a missing result as a problem."""

import pytest

from dq_sample_helpers import RUN_AT, make_check


def broken_and_good_checks(check_rows):
    """Three broken checks placed between two good ones from the configuration."""
    good_first = check_rows[0]     # not_null on dim_customer: fails with 1 row
    good_last = check_rows[3]      # unique_key on fact_billing: passes
    missing_table = make_check(check_id="21", check_name="Table that does not exist",
                               check_type="not_null", target_table="missing_table", column_name="KUNNR")
    unknown_type = make_check(check_id="22", check_name="Misspelt type", check_type="not_nul",
                              target_table="fact_billing", column_name="KUNNR")
    missing_column = make_check(check_id="23", check_name="Column that does not exist",
                                check_type="allowed_values", target_table="fact_billing",
                                column_name="AUART", allowed_values="F2")
    return [good_first, missing_table, unknown_type, missing_column, good_last]


def test_a_broken_check_becomes_error_and_the_rest_still_run(dq_nb, check_rows, read_table):
    results = dq_nb.run_checks(broken_and_good_checks(check_rows), read_table, "run-test", RUN_AT)
    assert [result["check_id"] for result in results] == [1, 21, 22, 23, 4]
    assert [result["status"] for result in results] == ["fail", "error", "error", "error", "pass"]
    # The good checks still report what they found
    assert results[0]["failed_row_count"] == 1
    assert results[4]["failed_row_count"] == 0


def test_error_results_say_why(dq_nb, check_rows, read_table):
    results = dq_nb.run_checks(broken_and_good_checks(check_rows), read_table, "run-test", RUN_AT)
    messages = [result["error_message"] for result in results[1:4]]
    assert messages[0] == "KeyError: 'Table lh_gold.missing_table not found'"
    assert messages[1] == "ValueError: Unknown check type: not_nul"
    assert messages[2] == "ValueError: Columns ['AUART'] not found in lh_gold.fact_billing"
    # An error is never counted as zero failed rows
    assert [result["failed_row_count"] for result in results[1:4]] == [None, None, None]


def test_a_bad_config_value_becomes_error(dq_nb, read_table):
    check = make_check(check_id="24", check_type="freshness", target_table="fact_billing",
                       column_name="source_extracted_at", max_age_hours="one day")
    result = dq_nb.run_one_check(check, read_table, "run-test", RUN_AT)
    assert result["status"] == "error"
    assert result["error_message"].startswith("ValueError:")


def test_result_rows_have_one_shape(dq_nb, results_by_id):
    expected_fields = set(dq_nb.RESULT_SCHEMA.fieldNames())
    for result in results_by_id.values():
        assert set(result) == expected_fields
        assert result["run_id"] == "run-test"
        assert result["run_at"] == RUN_AT
        assert result["run_date"] == RUN_AT.date()
    assert results_by_id[5]["target_table"] == "lh_gold.fact_billing"


def test_results_to_dataframe_keeps_every_row(dq_nb, spark, results_by_id):
    results_df = dq_nb.results_to_dataframe(spark, list(results_by_id.values()))
    assert results_df.schema == dq_nb.RESULT_SCHEMA
    assert results_df.count() == 11
    assert results_df.filter("status = 'fail'").count() == 7


def test_summary_counts_failures_errors_and_unrecorded_checks(dq_nb, check_rows, results_by_id):
    results = list(results_by_id.values())
    summary = dq_nb.summarise_results(check_rows, results)
    assert summary == {"checks": 11, "passed": 4, "failed": 7, "errors": 0, "unrecorded": 0, "problem_count": 7}


def test_a_check_without_a_result_counts_as_a_problem(dq_nb, check_rows, results_by_id):
    # Check 9 passes, but its result was never written
    written = [result for result in results_by_id.values() if result["check_id"] != 9]
    assert dq_nb.unrecorded_check_ids(check_rows, written) == [9]
    summary = dq_nb.summarise_results(check_rows, written)
    assert summary["passed"] == 3
    assert summary["unrecorded"] == 1
    assert summary["problem_count"] == 8


def test_select_checks_splits_quality_from_freshness(dq_nb, check_rows):
    rows = [dict(row) for row in check_rows]
    rows[0]["is_active"] = "0"
    quality_ids = [row["check_id"] for row in dq_nb.select_checks(rows, "quality")]
    freshness_ids = [row["check_id"] for row in dq_nb.select_checks(rows, "freshness")]
    assert quality_ids == ["2", "3", "4", "5", "6", "9", "10", "11"]   # check 1 is switched off
    assert freshness_ids == ["7", "8"]


def test_check_dimension_has_one_row_per_check(dq_nb, spark, check_rows):
    dim_check = dq_nb.build_check_dimension(spark, check_rows)
    assert dim_check.count() == 11
    assert dim_check.select("check_id").distinct().count() == 11


def test_check_dimension_stops_on_a_repeated_check_id(dq_nb, spark, check_rows):
    with pytest.raises(ValueError, match="check_id 2 appears more than once"):
        dq_nb.build_check_dimension(spark, check_rows + [check_rows[1]])


def test_each_check_reads_its_own_workspace_and_lakehouse(dq_nb, check_rows):
    reconciliation = check_rows[10]
    assert dq_nb.onelake_table_path(dq_nb.target_ref(reconciliation)) == (
        "abfss://ws_gold@onelake.dfs.fabric.microsoft.com/lh_gold.Lakehouse/Tables/fact_billing")
    assert dq_nb.onelake_table_path(dq_nb.other_ref(reconciliation)) == (
        "abfss://ws_data@onelake.dfs.fabric.microsoft.com/lh_bronze.Lakehouse/Tables/billing_totals")
