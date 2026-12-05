# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "jupyter", "jupyter_kernel_name": "python3.11" },
# META   "dependencies": {}
# META }

# MARKDOWN ********************

# # nb_check_cycle_health
# The last step of every cycle. A pure-Python notebook: no Spark session.
# 
# - **Cycle health.** The objects that should have reported (every Silver view of the load group, plus Gold) are compared with the rows this cycle wrote to `meta.run_log`. A `failed` row, or no row at all, turns the cycle red. The message names each object and its reason.
# - **Freshness statistics.** The same median, max and "windows over 20 minutes" as the SQL views in `03_freshness_views.sql`, in Python, to check them on a log extract.

# PARAMETERS CELL ********************

cycle_id = "manual"
expected_json = "[]"
cycle_log_json = "[]"
gold_object = "gold.fact_workcentre_day"

# METADATA ********************

# META { "language": "python", "language_group": "jupyter_python" }

# CELL ********************

import json
import statistics
from datetime import datetime

FRESHNESS_LIMIT_MINUTES = 20
NEVER_REPORTED = "no log row: the object never reported in this cycle"

# METADATA ********************

# META { "language": "python", "language_group": "jupyter_python" }

# MARKDOWN ********************

# ## Cycle health

# CELL ********************

def expected_objects(load_table_rows, gold_object_name):
    """Every object that must report in a cycle: the Silver views of the load group, then Gold.

    Example: expected_objects([{"silver_view": "sap.afru"}, {"silver_view": "sap.afvv"}], "gold.fact_workcentre_day")
             -> ["sap.afru", "sap.afvv", "gold.fact_workcentre_day"]
    """
    names = []
    for row in load_table_rows:
        names.append(row["silver_view"])
    names.append(gold_object_name)
    return names


def latest_row_per_object(log_rows):
    """The last log row of each object (by logged_at), as a dict keyed by object name.

    Example: two rows for sap.afvv, "failed" at 07:13 and "refreshed" at 07:15 -> the "refreshed" row
    """
    latest = {}
    for row in sorted(log_rows, key=lambda item: item["logged_at"]):
        latest[row["object_name"]] = row
    return latest


def find_failures(expected, log_rows):
    """The objects that failed or never reported, each with its reason, in expected order.

    Example: expected ["sap.afru", "sap.crhd"], log has only sap.afru "refreshed"
             -> [{"object_name": "sap.crhd", "reason": "no log row: ..."}]
    """
    latest = latest_row_per_object(log_rows)
    failures = []
    for name in expected:
        # Step 1: no row at all means the object never started or never reached its log step
        if name not in latest:
            failures.append({"object_name": name, "reason": NEVER_REPORTED})
            continue
        # Step 2: a failed row carries its own reason
        row = latest[name]
        if row["status"] == "failed":
            failures.append({"object_name": name, "reason": row["reason"] or "failed without a reason"})
    return failures


def health_message(cycle_id, failures, expected_count):
    """One readable line for the run status.

    Example: health_message("run-07", [{"object_name": "sap.afvv", "reason": "timeout"}], 7)
             -> "Cycle run-07 is red: 1 of 7 objects failed. sap.afvv: timeout"
    """
    if not failures:
        return "Cycle " + cycle_id + " is green: all " + str(expected_count) + " objects reported."
    details = []
    for failure in failures:
        details.append(failure["object_name"] + ": " + failure["reason"])
    head = "Cycle " + cycle_id + " is red: " + str(len(failures)) + " of " + str(expected_count) + " objects failed. "
    return head + "; ".join(details)


def evaluate_cycle_health(cycle_id, expected, log_rows):
    """The verdict of one cycle: healthy or not, the failures, and the message.

    Example: evaluate_cycle_health("run-01", ["sap.afru"], [{"object_name": "sap.afru", "status": "skipped", ...}])
             -> {"healthy": True, "failures": [], "message": "Cycle run-01 is green: ..."}
    """
    # Step 1: keep only this cycle's rows
    cycle_rows = [row for row in log_rows if row["cycle_id"] == cycle_id]
    # Step 2: compare expected with reported
    failures = find_failures(expected, cycle_rows)
    # Step 3: one verdict, one message
    return {
        "healthy": not failures,
        "failures": failures,
        "message": health_message(cycle_id, failures, len(expected)),
    }

# METADATA ********************

# META { "language": "python", "language_group": "jupyter_python" }

# MARKDOWN ********************

# ## Freshness statistics
# The objective: no gap over 20 minutes between two Gold refreshes. A skipped cycle is not a refresh,
# so a quiet night shows as a long gap; read the statistics over a working day.

# CELL ********************

def parse_utc(text):
    """A log timestamp as a datetime (UTC). Example: "2026-11-03T06:02:30Z" -> datetime(2026, 11, 3, 6, 2, 30)."""
    clean = text.strip().replace("T", " ").replace("Z", "")
    return datetime.strptime(clean[:19], "%Y-%m-%d %H:%M:%S")


def refresh_times(log_rows, object_name):
    """The times an object was really refreshed, oldest first. Skipped and failed rows do not count.

    Example: rows refreshed 06:02:30, skipped 06:14:00, refreshed 06:26:30 -> [06:02:30, 06:26:30]
    """
    times = []
    for row in log_rows:
        if row["object_name"] == object_name and row["status"] == "refreshed":
            times.append(parse_utc(row["logged_at"]))
    return sorted(times)


def refresh_windows(times):
    """Each window between two refreshes: (start, end, minutes).

    Example: [06:02:30, 06:14:00] -> [(06:02:30, 06:14:00, 11.5)]
    """
    windows = []
    for start, end in zip(times, times[1:]):
        minutes = (end - start).total_seconds() / 60.0
        windows.append((start, end, minutes))
    return windows


def freshness_summary(log_rows, object_name, limit_minutes=FRESHNESS_LIMIT_MINUTES):
    """Median and max gap between refreshes, and the windows over the limit.

    Example: gaps 11.5, 12.5, 24.0 -> {"windows": 3, "median_gap_minutes": 12.5,
                                        "max_gap_minutes": 24.0, "breaches": [(.., .., 24.0)]}
    """
    # Step 1: the windows between real refreshes
    windows = refresh_windows(refresh_times(log_rows, object_name))
    if not windows:
        return {"windows": 0, "median_gap_minutes": None, "max_gap_minutes": None, "breaches": []}
    # Step 2: the statistics, worst case included
    gaps = [window[2] for window in windows]
    breaches = [window for window in windows if window[2] > limit_minutes]
    return {
        "windows": len(windows),
        "median_gap_minutes": statistics.median(gaps),
        "max_gap_minutes": max(gaps),
        "breaches": breaches,
    }

# METADATA ********************

# META { "language": "python", "language_group": "jupyter_python" }

# CELL ********************

# fabric-only
cycle_rows = json.loads(cycle_log_json)
expected = expected_objects(json.loads(expected_json), gold_object)
verdict = evaluate_cycle_health(cycle_id, expected, cycle_rows)
notebookutils.notebook.exit(json.dumps({"healthy": verdict["healthy"], "message": verdict["message"]}))

# METADATA ********************

# META { "language": "python", "language_group": "jupyter_python" }
