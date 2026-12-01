"""The "did my input change?" gate: skip when nothing changed, run when it did, and say why."""

import pytest


class Recorder:
    """A fake refresh that remembers whether it was called, and can fail on purpose."""

    def __init__(self, error=None):
        self.calls = 0
        self.error = error

    def __call__(self):
        self.calls += 1
        if self.error is not None:
            raise self.error


# ---------- the gate rule ----------

def test_gate_skips_when_marker_did_not_move(gold_nb):
    assert gold_nb.has_input_changed(12, 12) is False
    assert gold_nb.has_input_changed("2026-11-03 06:25:00", "2026-11-03 06:25:00") is False


def test_gate_runs_when_marker_moved(gold_nb):
    assert gold_nb.has_input_changed(13, 12) is True
    assert gold_nb.has_input_changed("2026-11-03 06:49:20", "2026-11-03 06:25:00") is True


def test_gate_runs_on_first_run_and_never_on_unknown_source(gold_nb):
    assert gold_nb.has_input_changed(5, None) is True
    assert gold_nb.has_input_changed(None, 5) is False


def test_blank_pipeline_parameter_is_no_marker(gold_nb):
    assert gold_nb.marker_or_none("  ") is None
    assert gold_nb.marker_or_none(" 2026-11-03 06:25:00 ") == "2026-11-03 06:25:00"


# ---------- the Gold step: gate + freshness row ----------

def test_gold_step_skips_and_does_not_refresh_when_silver_did_not_change(gold_nb):
    refresh = Recorder()
    row = gold_nb.refresh_with_logging("run-04", "2026-11-03 06:25:00", "2026-11-03 06:25:00",
                                       refresh, logged_at="2026-11-03 06:38:00")
    assert refresh.calls == 0
    assert row["status"] == "skipped"
    assert row["reason"] == "no Silver change"
    assert row["object_name"] == "gold.fact_workcentre_day"


def test_gold_step_refreshes_when_silver_changed(gold_nb):
    refresh = Recorder()
    row = gold_nb.refresh_with_logging("run-05", "2026-11-03 06:49:20", "2026-11-03 06:25:00",
                                       refresh, logged_at="2026-11-03 06:50:30")
    assert refresh.calls == 1
    assert row == {
        "cycle_id": "run-05",
        "object_name": "gold.fact_workcentre_day",
        "status": "refreshed",
        "reason": "",
        "source_marker": "2026-11-03 06:49:20",
        "logged_at": "2026-11-03 06:50:30",
    }


def test_gold_step_turns_an_error_into_a_failed_row_with_the_real_reason(gold_nb):
    refresh = Recorder(error=ValueError("lh_silver.sap.afru not found"))
    row = gold_nb.refresh_with_logging("run-07", "2026-11-03 07:13:00", "2026-11-03 07:01:00", refresh)
    assert refresh.calls == 1
    assert row["status"] == "failed"
    assert row["reason"] == "ValueError: lh_silver.sap.afru not found"


def test_gold_step_fails_loudly_when_the_marker_is_unknown(gold_nb):
    refresh = Recorder()
    row = gold_nb.refresh_with_logging("run-01", None, "2026-11-03 06:01:25", refresh)
    assert refresh.calls == 0
    assert row["status"] == "failed"
    assert "cannot tell" in row["reason"]


def test_freshness_row_rejects_an_unknown_status(gold_nb):
    with pytest.raises(ValueError):
        gold_nb.freshness_row("run-01", "sap.afru", "ok", "", 1, "2026-11-03 06:01:00")


# ---------- the Bronze check: latest Delta version, read without Spark ----------

def test_latest_version_survives_aged_out_history(bronze_nb):
    listing = [
        "00000000000000000010.checkpoint.parquet",
        "00000000000000000011.json",
        "00000000000000000012.json",
        "_last_checkpoint",
    ]
    assert bronze_nb.latest_version_from_log(listing) == 12


def test_unreadable_log_gives_minus_one_not_no_change(bronze_nb):
    rows = [
        {"sap_table": "AFRU", "silver_view": "sap.afru", "silver_version_consumed": 11},
        {"sap_table": "CRHD", "silver_view": "sap.crhd", "silver_version_consumed": 4},
    ]
    listings = {"AFRU": ["00000000000000000012.json"], "CRHD": []}
    result = bronze_nb.add_bronze_versions(rows, listings)
    assert [row["bronze_version"] for row in result] == [12, -1]
    assert "bronze_version" not in rows[0]
