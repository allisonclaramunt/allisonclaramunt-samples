"""Each check type finds exactly the violations planted in data/, and clean data passes."""

import pytest

from dq_sample_helpers import RUN_AT, make_check, make_reader

# check_id -> (status, failed_row_count, sample_keys) on the planted data.
EXPECTED = {
    1: ("fail", 1, "SYS_B|Unnamed account"),       # not_null: one customer with a blank KUNNR
    2: ("pass", 0, ""),                            # not_null: every billing row has a VBELN
    3: ("fail", 2, "0000100023|SYS_A"),            # unique_key: two current rows for one customer
    4: ("pass", 0, ""),                            # unique_key: billing items are unique
    5: ("fail", 1, "0000199999"),                  # referential: one billing row with an unknown customer
    6: ("fail", 1, "S1"),                          # allowed_values: one billing type outside the list
    7: ("fail", 1, "newest source_extracted_at 2026-11-23 22:00:00"),  # freshness: stale material data
    8: ("pass", 0, ""),                            # freshness: billing extracted 8 hours ago
    9: ("pass", 0, ""),                            # row_count_min: 12 billing rows, minimum 10
    10: ("fail", 1, "rows 0, min 1"),              # row_count_min: empty returns table
    11: ("fail", 1, "2000"),                       # reconciliation: company 2000 misses 1250.00
}


@pytest.mark.parametrize("check_id", sorted(EXPECTED))
def test_each_check_finds_exactly_the_planted_violations(results_by_id, check_id):
    status, failed_rows, samples = EXPECTED[check_id]
    result = results_by_id[check_id]
    assert result["status"] == status
    assert result["failed_row_count"] == failed_rows
    assert result["sample_keys"] == samples
    assert result["error_message"] is None


def test_every_configured_check_has_a_result(results_by_id, check_rows):
    assert sorted(results_by_id) == sorted(int(row["check_id"]) for row in check_rows)


def test_measured_values(results_by_id):
    assert results_by_id[7]["measured_value"] == 104.0    # hours since the material extraction
    assert results_by_id[8]["measured_value"] == 8.0      # hours since the billing extraction
    assert results_by_id[9]["measured_value"] == 12.0     # billing rows
    assert results_by_id[10]["measured_value"] == 0.0     # returns rows
    assert results_by_id[11]["measured_value"] == 1254.75  # 4.75 (company 1000) + 1250.00 (company 2000)


def test_not_null_treats_blank_strings_as_missing(dq_nb, spark):
    frames = {"lh_gold.dim_x": spark.createDataFrame([("0000100001",), ("",), ("   ",), (None,)], "KUNNR string")}
    check = make_check(check_id="1", check_type="not_null", target_table="dim_x", column_name="KUNNR")
    result = dq_nb.run_one_check(check, make_reader(frames), "run-test", RUN_AT)
    assert result["status"] == "fail"
    assert result["failed_row_count"] == 3


def test_unique_key_respects_the_row_filter(dq_nb, read_table):
    # Without the is_current filter, customer 0000100025 (one closed and one current version) repeats as well
    check = make_check(check_id="3", check_type="unique_key", target_table="dim_customer",
                       key_columns="KUNNR,source_system")
    result = dq_nb.run_one_check(check, read_table, "run-test", RUN_AT)
    assert result["failed_row_count"] == 4
    assert result["sample_keys"] == "0000100023|SYS_A; 0000100025|SYS_A"


@pytest.fixture(scope="module")
def clean_frames(spark):
    """A small data set with no violation at all."""
    customers = spark.createDataFrame(
        [("0000100001", "SYS_A", "2026-11-28 01:00:00"), ("0000100002", "SYS_B", "2026-11-28 01:00:00")],
        "KUNNR string, source_system string, source_extracted_at string",
    )
    billing = spark.createDataFrame(
        [("0090000001", "000010", "1000", "0000100001", "F2", "100.00"),
         ("0090000002", "000010", "1000", "0000100002", "G2", "-20.00")],
        "VBELN string, POSNR string, BUKRS string, KUNNR string, FKART string, NETWR string",
    )
    totals = spark.createDataFrame([("1000", "80.00")], "BUKRS string, NETWR_total string")
    return {"lh_gold.dim_clean": customers, "lh_gold.fact_clean": billing, "lh_bronze.totals_clean": totals}


def clean_checks():
    """One check of every type, pointed at the clean data."""
    return [
        make_check(check_id="1", check_type="not_null", target_table="fact_clean", column_name="KUNNR"),
        make_check(check_id="2", check_type="unique_key", target_table="fact_clean", key_columns="VBELN,POSNR"),
        make_check(check_id="3", check_type="referential", target_table="fact_clean", column_name="KUNNR",
                   ref_workspace="ws_gold", ref_lakehouse="lh_gold", ref_table="dim_clean", ref_column="KUNNR"),
        make_check(check_id="4", check_type="allowed_values", target_table="fact_clean", column_name="FKART",
                   allowed_values="F2,G2,RE"),
        make_check(check_id="5", check_type="freshness", target_table="dim_clean",
                   column_name="source_extracted_at", max_age_hours="26"),
        make_check(check_id="6", check_type="row_count_min", target_table="fact_clean", min_rows="2"),
        make_check(check_id="7", check_type="reconciliation", target_table="fact_clean", column_name="NETWR",
                   key_columns="BUKRS", ref_workspace="ws_data", ref_lakehouse="lh_bronze",
                   ref_table="totals_clean", ref_column="NETWR_total", tolerance_pct="0"),
    ]


def test_clean_data_passes_every_check_type(dq_nb, clean_frames):
    results = dq_nb.run_checks(clean_checks(), make_reader(clean_frames), "run-test", RUN_AT)
    assert set(result["check_type"] for result in results) == set(dq_nb.CHECK_BUILDERS)
    assert [result["status"] for result in results] == ["pass"] * 7
    assert [result["failed_row_count"] for result in results] == [0] * 7


def test_freshness_uses_the_data_age_not_the_refresh_time(dq_nb, read_table, check_rows):
    material_check = dict(check_rows[6])
    assert material_check["check_id"] == "7"
    # dim_material was loaded into Gold half an hour before the run ...
    by_refresh = dict(material_check, column_name="gold_loaded_at")
    refresh_result = dq_nb.run_one_check(by_refresh, read_table, "run-test", RUN_AT)
    assert refresh_result["status"] == "pass"
    assert refresh_result["measured_value"] == 0.5
    # ... but its source data was extracted 104 hours before, so the configured check fails
    data_result = dq_nb.run_one_check(material_check, read_table, "run-test", RUN_AT)
    assert data_result["status"] == "fail"
    assert data_result["measured_value"] == 104.0


def test_freshness_on_an_empty_table_fails(dq_nb, read_table):
    check = make_check(check_id="12", check_type="freshness", target_table="fact_returns",
                       column_name="source_extracted_at", max_age_hours="26")
    result = dq_nb.run_one_check(check, read_table, "run-test", RUN_AT)
    assert result["status"] == "fail"
    assert result["sample_keys"] == "no source_extracted_at value"


@pytest.mark.parametrize("tolerance_pct, company_1000_passes", [("0.5", True), ("0.15", True), ("0.1", False)])
def test_reconciliation_within_the_tolerance_passes(dq_nb, read_table, check_rows, tolerance_pct, company_1000_passes):
    # Company 1000: Gold 3205.25, source 3210.00, a gap of 4.75 (0.148 %)
    check = dict(check_rows[10], tolerance_pct=tolerance_pct)
    result = dq_nb.run_one_check(check, read_table, "run-test", RUN_AT)
    failing_companies = result["sample_keys"].split("; ")
    assert ("1000" not in failing_companies) == company_1000_passes
    assert "2000" in failing_companies


def test_reconciliation_flags_a_group_missing_on_one_side(dq_nb, spark):
    gold = spark.createDataFrame([("1000", "50.00")], "BUKRS string, NETWR string")
    source = spark.createDataFrame([("1000", "50.00"), ("3000", "10.00")], "BUKRS string, NETWR_total string")
    frames = {"lh_gold.fact_x": gold, "lh_bronze.totals_x": source}
    check = make_check(check_id="1", check_type="reconciliation", target_table="fact_x", column_name="NETWR",
                       key_columns="BUKRS", ref_workspace="ws_data", ref_lakehouse="lh_bronze",
                       ref_table="totals_x", ref_column="NETWR_total", tolerance_pct="1")
    result = dq_nb.run_one_check(check, make_reader(frames), "run-test", RUN_AT)
    assert result["status"] == "fail"
    assert result["sample_keys"] == "3000"
