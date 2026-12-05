"""The 20-minute SLA on fake log rows: latency on moved cycles only, data age, cadence, failed cycles apart.

Pure Python: no Spark and no database.
- data/run_log_sla.csv: the Gold rows of 52 cycles, from an evening shift, through a night with no postings,
  to the next morning.
- data/cycle_run_sla.csv: all 54 cycles in the cycle log, including one that failed and one that never finished.
"""

import csv
import importlib.util
import re
from datetime import datetime
from pathlib import Path

import pytest

SAMPLE = Path(__file__).resolve().parent.parent
DATA = SAMPLE / "data"
NOW = datetime(2026, 11, 6, 7, 10, 0)


def load_module(path):
    """Import a plain .py file by its path."""
    spec = importlib.util.spec_from_file_location(path.stem, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_rows(file_name):
    """A sample CSV as a list of dicts of text."""
    with open(DATA / file_name, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


@pytest.fixture(scope="module")
def sla():
    return load_module(SAMPLE / "sla" / "sla_measures.py")


@pytest.fixture(scope="module")
def log_rows():
    return read_rows("run_log_sla.csv")


@pytest.fixture(scope="module")
def cycle_runs():
    return read_rows("cycle_run_sla.csv")


@pytest.fixture(scope="module")
def cycles(sla, log_rows):
    return sla.gold_cycles(log_rows)


def ids(rows):
    return [row["cycle_id"] for row in rows]


# ---------------------------------------------------------------- measure 1: pipeline latency = the SLA

def test_only_cycles_where_the_data_moved_have_a_latency(sla, cycles):
    latencies = sla.pipeline_latency(cycles)
    # run-001 is the first row (nothing to compare), run-007 refreshed to the same content, the night is skipped
    assert ids(latencies) == ["run-002", "run-003", "run-004", "run-005", "run-006", "run-010",
                              "run-051", "run-052", "run-053", "run-054"]


def test_a_cycle_over_20_minutes_counts_as_a_breach(sla, cycles):
    over = [row for row in sla.pipeline_latency(cycles) if row["over_limit"]]
    assert [(row["cycle_id"], row["latency_minutes"]) for row in over] == [("run-005", 23.0)]


def test_the_other_moved_cycles_land_in_11_to_12_minutes(sla, cycles):
    in_time = [row["latency_minutes"] for row in sla.pipeline_latency(cycles) if not row["over_limit"]]
    assert min(in_time) == 11.25
    assert max(in_time) == 12.0


def test_a_refresh_with_the_same_content_is_not_a_moved_cycle(cycles):
    run_007 = [cycle for cycle in cycles if cycle["cycle_id"] == "run-007"][0]
    assert run_007["status"] == "refreshed"
    assert run_007["data_moved"] is False


def test_a_changed_content_with_the_same_stamp_still_counts_as_moved(sla):
    rows = [
        {"cycle_id": "a", "object_name": sla.GOLD_OBJECT, "status": "refreshed", "logged_at": "2026-11-05 20:11:30",
         "data_as_of": "2026-11-05 20:00:00", "content_value": "10.00"},
        {"cycle_id": "b", "object_name": sla.GOLD_OBJECT, "status": "refreshed", "logged_at": "2026-11-05 20:23:30",
         "data_as_of": "2026-11-05 20:00:00", "content_value": "12.00"},
    ]
    assert ids(sla.pipeline_latency(sla.gold_cycles(rows))) == ["b"]


# ---------------------------------------------------------------- measure 2: data age

def test_a_night_with_no_postings_is_not_a_breach(sla, cycles):
    night = [cycle for cycle in cycles if cycle["status"] == "skipped"]
    assert len(night) == 40
    # the data grows old all night ...
    assert max(sla.data_age(night), key=lambda row: row["data_age_minutes"])["data_age_minutes"] == 482.0
    # ... but no night cycle carried new data, so none of them has a latency to judge
    night_ids = set(ids(night))
    assert not [row for row in sla.pipeline_latency(cycles) if row["cycle_id"] in night_ids]


def test_data_age_as_the_sla_would_raise_41_false_alarms(sla, cycles):
    ages_over = [row for row in sla.data_age(cycles) if row["data_age_minutes"] > 20]
    latency_over = [row for row in sla.pipeline_latency(cycles) if row["over_limit"]]
    assert len(ages_over) == 41
    assert len(latency_over) == 1


# ---------------------------------------------------------------- measure 3: delivery cadence

def test_cadence_reads_the_quiet_night_as_one_long_window(sla, log_rows):
    cadence = sla.delivery_cadence(log_rows)
    assert cadence["windows"] == 11
    assert cadence["max_window_minutes"] == 492.35
    assert cadence["windows_over_limit"] == 3


# ---------------------------------------------------------------- failed cycles, reported on their own

def test_the_gold_rows_alone_show_no_failed_cycle(log_rows):
    assert not [row for row in log_rows if row["status"] == "failed"]
    assert not {"run-008", "run-009"} & set(ids(log_rows))


def test_failed_cycles_come_from_the_cycle_log(sla, cycle_runs):
    found = sla.failed_cycles(cycle_runs, NOW)
    assert [(row["cycle_id"], row["outcome"]) for row in found] == [("run-008", "failed"),
                                                                     ("run-009", "never finished")]


def test_a_cycle_still_running_is_not_failed_yet(sla):
    runs = [{"cycle_id": "run-x", "started_at": "2026-11-06 07:00:00", "status": "running", "message": ""}]
    assert sla.failed_cycles(runs, NOW) == []


# ---------------------------------------------------------------- the reading and the stamp

def test_summary_gives_the_verdict_on_latency_only(sla, log_rows, cycle_runs):
    summary = sla.sla_summary(log_rows, cycle_runs, NOW)
    assert summary["gold_cycles"] == 52
    assert summary["moved_cycles"] == 10
    assert summary["cycles_over_limit"] == 1
    assert summary["failed_cycles"] == 2
    assert summary["verdict"] == "SLA breached"


def test_without_the_slow_cycle_the_day_is_within_sla(sla, log_rows, cycle_runs):
    without_slow = [row for row in log_rows if row["cycle_id"] != "run-005"]
    summary = sla.sla_summary(without_slow, cycle_runs, NOW)
    assert summary["cycles_over_limit"] == 0
    assert summary["verdict"] == "within SLA"
    assert summary["max_data_age_minutes"] == 482.0


def test_the_stamp_moves_only_when_the_content_changes(sla):
    earlier, now = datetime(2026, 11, 5, 20, 0), datetime(2026, 11, 5, 20, 12, 30)
    assert sla.next_stamp("refreshed", 120.0, earlier, 100.0, now) == (now, 120.0)
    assert sla.next_stamp("refreshed", 100.0, earlier, 100.0, now) == (earlier, 100.0)
    assert sla.next_stamp("skipped", None, earlier, 100.0, now) == (earlier, 100.0)
    assert sla.next_stamp("failed", None, earlier, 100.0, now) == (earlier, 100.0)
    assert sla.next_stamp("refreshed", 100.0, None, None, now) == (now, 100.0)


def test_the_sample_rows_follow_the_stamp_rule(sla, log_rows, cycle_runs):
    started = {run["cycle_id"]: sla.parse_utc(run["started_at"]) for run in cycle_runs}
    previous_as_of, previous_value = None, None
    for row in log_rows:
        new_value = sla.parse_number(row["content_value"]) if row["status"] == "refreshed" else None
        expected = sla.next_stamp(row["status"], new_value, previous_as_of, previous_value, started[row["cycle_id"]])
        assert (sla.parse_utc(row["data_as_of"]), sla.parse_number(row["content_value"])) == expected
        previous_as_of, previous_value = expected


# ---------------------------------------------------------------- the T-SQL says the same

def test_the_views_use_the_same_rules():
    text = (SAMPLE / "sql" / "05_sla_measures.sql").read_text(encoding="utf-8")
    for view in ("v_sla_gold_cycles", "v_sla_pipeline_latency", "v_sla_data_age", "v_sla_failed_cycles",
                 "v_sla_day_summary"):
        assert re.search(r"CREATE OR ALTER VIEW meta\." + view + r"\b", text)
    assert "WHERE data_moved = 1" in text
    assert "minutes_behind > 20" in text
    assert "DATEADD(MINUTE, -30, SYSUTCDATETIME())" in text
