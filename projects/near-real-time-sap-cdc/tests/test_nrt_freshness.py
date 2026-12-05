"""Freshness statistics on the run-log sample: median and max gap between Gold refreshes, and windows over 20 minutes."""

from datetime import datetime

GOLD = "gold.fact_workcentre_day"


def test_only_real_refreshes_count(health_nb, run_log_rows):
    times = health_nb.refresh_times(run_log_rows, GOLD)
    # 12 cycles in the sample, 3 of them skipped Gold.
    assert len(times) == 9
    assert times[0] == datetime(2026, 11, 3, 6, 2, 30)
    assert times[-1] == datetime(2026, 11, 3, 8, 14, 0)


def test_median_and_max_gap(health_nb, run_log_rows):
    summary = health_nb.freshness_summary(run_log_rows, GOLD)
    # Gaps: 11.5, 12.5, 24.0, 11.5, 12.5, 11.5, 12.5, 35.5
    assert summary["windows"] == 8
    assert summary["median_gap_minutes"] == 12.5
    assert summary["max_gap_minutes"] == 35.5


def test_windows_over_20_minutes(health_nb, run_log_rows):
    breaches = health_nb.freshness_summary(run_log_rows, GOLD)["breaches"]
    assert [(start.strftime("%H:%M:%S"), end.strftime("%H:%M:%S"), minutes) for start, end, minutes in breaches] == [
        ("06:26:30", "06:50:30", 24.0),
        ("07:38:30", "08:14:00", 35.5),
    ]


def test_a_stricter_limit_finds_more_windows(health_nb, run_log_rows):
    breaches = health_nb.freshness_summary(run_log_rows, GOLD, limit_minutes=12)["breaches"]
    assert len(breaches) == 5


def test_no_refresh_gives_no_statistics(health_nb):
    summary = health_nb.freshness_summary([], GOLD)
    assert summary == {"windows": 0, "median_gap_minutes": None, "max_gap_minutes": None, "breaches": []}


def test_endpoint_timestamps_are_read_too(health_nb):
    assert health_nb.parse_utc("2026-11-03T06:02:30Z") == datetime(2026, 11, 3, 6, 2, 30)
