"""Cycle health: red if any expected object failed or never reported, and the message names it."""

SILVER_ROWS = [
    {"sap_table": "AFRU", "silver_view": "sap.afru"},
    {"sap_table": "AFKO", "silver_view": "sap.afko"},
    {"sap_table": "AFPO", "silver_view": "sap.afpo"},
    {"sap_table": "AFVC", "silver_view": "sap.afvc"},
    {"sap_table": "AFVV", "silver_view": "sap.afvv"},
    {"sap_table": "CRHD", "silver_view": "sap.crhd"},
]
GOLD = "gold.fact_workcentre_day"


def expected(health_nb):
    return health_nb.expected_objects(SILVER_ROWS, GOLD)


def test_expected_objects_are_every_silver_view_plus_gold(health_nb):
    names = expected(health_nb)
    assert names[-1] == GOLD
    assert len(names) == 7


def test_cycle_with_skips_only_is_green(health_nb, run_log_rows):
    verdict = health_nb.evaluate_cycle_health("run-04", expected(health_nb), run_log_rows)
    assert verdict["healthy"] is True
    assert verdict["failures"] == []
    assert verdict["message"] == "Cycle run-04 is green: all 7 objects reported."


def test_failed_table_turns_cycle_red_and_names_table_and_reason(health_nb, run_log_rows):
    verdict = health_nb.evaluate_cycle_health("run-07", expected(health_nb), run_log_rows)
    assert verdict["healthy"] is False
    assert verdict["failures"] == [
        {"object_name": "sap.afvv", "reason": "Spark session timed out after 10 minutes"}
    ]
    assert verdict["message"] == (
        "Cycle run-07 is red: 1 of 7 objects failed. sap.afvv: Spark session timed out after 10 minutes"
    )


def test_table_that_never_reported_turns_cycle_red(health_nb, run_log_rows):
    # In run-09 the CRHD branch died before its log step: there is no row at all.
    verdict = health_nb.evaluate_cycle_health("run-09", expected(health_nb), run_log_rows)
    assert verdict["healthy"] is False
    assert [failure["object_name"] for failure in verdict["failures"]] == ["sap.crhd"]
    assert "never reported" in verdict["message"]


def test_several_failures_are_all_named_in_expected_order(health_nb):
    rows = [
        {"cycle_id": "c1", "object_name": "sap.afru", "status": "failed", "reason": "change log locked",
         "logged_at": "2026-11-03 06:01:00"},
        {"cycle_id": "c1", "object_name": GOLD, "status": "failed", "reason": "",
         "logged_at": "2026-11-03 06:02:00"},
    ]
    verdict = health_nb.evaluate_cycle_health("c1", ["sap.afru", "sap.afvv", GOLD], rows)
    assert verdict["message"] == (
        "Cycle c1 is red: 3 of 3 objects failed. "
        "sap.afru: change log locked; "
        "sap.afvv: no log row: the object never reported in this cycle; "
        + GOLD + ": failed without a reason"
    )


def test_a_later_retry_that_succeeded_wins(health_nb):
    rows = [
        {"cycle_id": "c2", "object_name": "sap.afvv", "status": "failed", "reason": "timeout",
         "logged_at": "2026-11-03 07:13:20"},
        {"cycle_id": "c2", "object_name": "sap.afvv", "status": "refreshed", "reason": "",
         "logged_at": "2026-11-03 07:15:00"},
    ]
    verdict = health_nb.evaluate_cycle_health("c2", ["sap.afvv"], rows)
    assert verdict["healthy"] is True


def test_rows_of_other_cycles_are_ignored(health_nb, run_log_rows):
    # run-07 holds a failure; run-08 must not inherit it.
    verdict = health_nb.evaluate_cycle_health("run-08", expected(health_nb), run_log_rows)
    assert verdict["healthy"] is True
