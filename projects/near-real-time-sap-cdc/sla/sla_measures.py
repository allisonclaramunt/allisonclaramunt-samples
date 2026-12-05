"""The 20-minute SLA, measured from the log rows: the same logic as sql/05_sla_measures.sql, in plain Python.

The T-SQL views are what runs in the metadata database; this module repeats their logic so it can be
tested locally on fake log rows, with no database and no Spark.

Three measures, three questions:
- pipeline_latency: how long a new record took from the cycle that picked it up to Gold. THE SLA.
  Counted only on cycles where the data moved; a cycle with nothing new has no journey to time.
- data_age: how old the newest record in Gold is, on every cycle. High on a quiet night, by design.
- delivery_cadence: how often a Gold refresh lands. A rhythm, not a latency.
Failed cycles come from the cycle log (failed_cycles), because a cycle that stops early writes no Gold row.

Standard library only. Python 3.8.
"""

from datetime import datetime, timedelta

GOLD_OBJECT = "gold.fact_workcentre_day"
SLA_LIMIT_MINUTES = 20
NEVER_FINISHED_AFTER_MINUTES = 30


# ---------------------------------------------------------------- small helpers

def parse_utc(text):
    """A log time as a datetime; blank means "not known".

    Example: parse_utc("2026-11-03 06:02:30") -> datetime(2026, 11, 3, 6, 2, 30); parse_utc("") -> None
    """
    if text is None or str(text).strip() == "":
        return None
    return datetime.strptime(str(text).strip()[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S")


def parse_number(text):
    """A content value as a float; blank means "not known".

    Example: parse_number("1234.50") -> 1234.5; parse_number("") -> None
    """
    if text is None or str(text).strip() == "":
        return None
    return float(text)


def minutes_between(start, end):
    """Minutes from start to end, two decimals.

    Example: minutes_between(datetime(2026, 11, 3, 6, 0), datetime(2026, 11, 3, 6, 12, 30)) -> 12.5
    """
    return round((end - start).total_seconds() / 60.0, 2)


def median(values):
    """The middle value (the mean of the two middle values for an even count); None for no values.

    Example: median([11.5, 24.0, 12.5]) -> 12.5
    """
    ordered = sorted(values)
    if not ordered:
        return None
    middle = len(ordered) // 2
    if len(ordered) % 2 == 1:
        return ordered[middle]
    return round((ordered[middle - 1] + ordered[middle]) / 2.0, 2)


# ---------------------------------------------------------------- what the cycle writes

def next_stamp(status, new_value, previous_as_of, previous_value, cycle_started_at):
    """data_as_of and content_value for this cycle's Gold row (the rule of meta.usp_log_gold_run).

    New content -> the stamp moves to this cycle's start. Same content, a skipped or a failed refresh -> carried over.
    Example: next_stamp("refreshed", 120.0, t1, 100.0, t2) -> (t2, 120.0)
             next_stamp("refreshed", 100.0, t1, 100.0, t2) -> (t1, 100.0)
             next_stamp("skipped", None, t1, 100.0, t2)    -> (t1, 100.0)
    """
    content_is_new = (status == "refreshed" and new_value is not None
                      and (previous_value is None or new_value != previous_value))
    if content_is_new:
        return cycle_started_at, new_value
    if status == "refreshed" and new_value is not None:
        return previous_as_of, new_value
    return previous_as_of, previous_value


# ---------------------------------------------------------------- the Gold rows

def gold_cycles(log_rows, gold_object=GOLD_OBJECT):
    """The stamped Gold rows, oldest first, each with minutes_behind and data_moved (meta.v_sla_gold_cycles).

    A cycle "moved" when data_as_of or content_value differs from the previous row. The first row has nothing
    to compare with, so it never counts as moved.
    Example: two rows with data_as_of 06:00 then 06:12 -> the second one has data_moved True
    """
    # Step 1: the Gold rows that carry a stamp, in time order
    rows = [row for row in log_rows if row["object_name"] == gold_object and parse_utc(row["data_as_of"])]
    rows.sort(key=lambda row: parse_utc(row["logged_at"]))
    # Step 2: compare each row with the one before
    cycles = []
    previous = None
    for row in rows:
        available_at = parse_utc(row["logged_at"])
        data_as_of = parse_utc(row["data_as_of"])
        content_value = parse_number(row["content_value"])
        moved = False
        if previous is not None:
            moved = data_as_of != previous["data_as_of"] or content_value != previous["content_value"]
        cycles.append({
            "cycle_id": row["cycle_id"],
            "status": row["status"],
            "available_at": available_at,
            "data_as_of": data_as_of,
            "content_value": content_value,
            "minutes_behind": minutes_between(data_as_of, available_at),
            "data_moved": moved,
        })
        previous = cycles[-1]
    return cycles


# ---------------------------------------------------------------- the three measures

def pipeline_latency(cycles, limit_minutes=SLA_LIMIT_MINUTES):
    """Measure 1, THE SLA: latency of the cycles that carried new data, with over_limit (meta.v_sla_pipeline_latency).

    Example: a moved cycle with data_as_of 08:00 available at 08:23 -> latency 23.0, over_limit True
    """
    latencies = []
    for cycle in cycles:
        if not cycle["data_moved"]:
            continue
        latencies.append({
            "cycle_id": cycle["cycle_id"],
            "available_at": cycle["available_at"],
            "latency_minutes": cycle["minutes_behind"],
            "over_limit": cycle["minutes_behind"] > limit_minutes,
        })
    return latencies


def data_age(cycles):
    """Measure 2: how old the newest record in Gold is, on every cycle (meta.v_sla_data_age).

    Example: a quiet-night cycle at 03:00 whose data_as_of is still 21:48 -> data_age_minutes 312.0
    """
    return [{
        "cycle_id": cycle["cycle_id"],
        "available_at": cycle["available_at"],
        "data_age_minutes": cycle["minutes_behind"],
        "data_moved": cycle["data_moved"],
    } for cycle in cycles]


def delivery_cadence(log_rows, gold_object=GOLD_OBJECT, limit_minutes=SLA_LIMIT_MINUTES):
    """Measure 3: the windows between two Gold refreshes (the reading of meta.v_freshness_summary).

    A skipped cycle is not a refresh, so a quiet night is one long window: a rhythm, not a late pipeline.
    Example: refreshes at 06:02, 06:14 and 06:50 -> windows 12.0 and 36.0, one over 20 minutes
    """
    # Step 1: the times Gold was really refreshed
    times = sorted(parse_utc(row["logged_at"]) for row in log_rows
                   if row["object_name"] == gold_object and row["status"] == "refreshed")
    # Step 2: the window between each refresh and the next
    windows = [minutes_between(start, end) for start, end in zip(times, times[1:])]
    return {
        "windows": len(windows),
        "median_window_minutes": median(windows),
        "max_window_minutes": max(windows) if windows else None,
        "windows_over_limit": len([minutes for minutes in windows if minutes > limit_minutes]),
    }


def failed_cycles(cycle_runs, now, never_finished_after=NEVER_FINISHED_AFTER_MINUTES):
    """Cycles that failed, or started and never closed their row (meta.v_sla_failed_cycles).

    These cycles stopped before Gold, so they have no Gold row: only the cycle log shows them.
    Example: a 'running' row started 45 minutes before now -> outcome "never finished"
    """
    found = []
    for run in cycle_runs:
        started_at = parse_utc(run["started_at"])
        # Step 1: closed as failed by the cycle itself
        if run["status"] == "failed":
            found.append({"cycle_id": run["cycle_id"], "started_at": started_at, "outcome": "failed",
                          "message": run["message"]})
            continue
        # Step 2: still 'running' long after any cycle should have ended
        if run["status"] == "running" and started_at < now - timedelta(minutes=never_finished_after):
            found.append({"cycle_id": run["cycle_id"], "started_at": started_at, "outcome": "never finished",
                          "message": run["message"]})
    return found


# ---------------------------------------------------------------- the reading

def sla_summary(log_rows, cycle_runs, now, limit_minutes=SLA_LIMIT_MINUTES):
    """The SLA verdict on latency only, with data age, cadence and failed cycles next to it.

    Example: 9 moved cycles, one at 23 minutes -> verdict "SLA breached", cycles_over_limit 1
    """
    cycles = gold_cycles(log_rows)
    latencies = pipeline_latency(cycles, limit_minutes)
    ages = data_age(cycles)
    over_limit = [latency for latency in latencies if latency["over_limit"]]
    latency_values = [latency["latency_minutes"] for latency in latencies]
    return {
        "gold_cycles": len(cycles),
        "moved_cycles": len(latencies),
        "min_latency_minutes": min(latency_values) if latency_values else None,
        "max_latency_minutes": max(latency_values) if latency_values else None,
        "cycles_over_limit": len(over_limit),
        "max_data_age_minutes": max(age["data_age_minutes"] for age in ages) if ages else None,
        "cadence": delivery_cadence(log_rows, limit_minutes=limit_minutes),
        "failed_cycles": len(failed_cycles(cycle_runs, now)),
        "verdict": "within SLA" if not over_limit else "SLA breached",
    }
