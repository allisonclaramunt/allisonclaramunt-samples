# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {
# META     "lakehouse": { "default_lakehouse_name": "lh_gold" }
# META   }
# META }

# MARKDOWN ********************

# # nb_refresh_gold_workcentre
# Builds the Gold fact `gold.fact_workcentre_day`: hours per production day, plant and work centre.
# 
# - **Actual hours** come from confirmations (AFRU.ISM01 in the unit AFRU.ILE01). A reversal row (AFRU.STZHL set) counts negative on its own posting date (AFRU.BUDAT).
# - **Planned hours** come from operations: standard value (AFVV.VGW03) times operation quantity (AFVV.MGVRG) per base quantity (AFVV.BMSCH).
# - **Target hours** come from the targets workbook, landed raw in Bronze, unpivoted here.
# 
# The notebook first asks **"did Silver change?"**. If not, it does nothing and returns a `skipped` freshness row.
# It always returns exactly one freshness row (`refreshed`, `skipped` or `failed`), and the pipeline writes it to `meta.run_log`.
# After a refresh it also returns `content_value`, a checksum of the fact, so the log can tell a refresh that brought new data from one that did not.

# PARAMETERS CELL ********************

cycle_id = "manual"
source_marker = ""
last_marker = ""
silver_schema = "lh_silver.sap"
targets_table = "lh_bronze.data_exchange.workcentre_targets"
gold_table = "lh_gold.gold.fact_workcentre_day"

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

import json
from datetime import datetime, timezone

from pyspark.sql import functions as F

GOLD_OBJECT = "gold.fact_workcentre_day"
GRAIN = ["production_day", "plant", "work_centre"]
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
VALID_STATUSES = ("refreshed", "skipped", "failed")

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Change gate
# Compare the source's last-change marker with the marker this object processed last time.
# A marker is anything that only grows: a Delta version, or the time Silver last changed.

# CELL ********************

def marker_or_none(text):
    """A pipeline parameter as a marker: blank means "not known".

    Example: marker_or_none("") -> None; marker_or_none("2026-11-03 06:01:25") -> "2026-11-03 06:01:25"
    """
    if text is None:
        return None
    if str(text).strip() == "":
        return None
    return str(text).strip()


def has_input_changed(source_marker, last_processed_marker):
    """True when the source moved past the marker processed last time.

    Example: has_input_changed(12, 11) -> True
             has_input_changed(12, 12) -> False
             has_input_changed(12, None) -> True   (never processed before)
             has_input_changed(None, 11) -> False  (source state unknown)
    """
    # Step 1: an unknown source state is never a reason to spend compute
    if source_marker is None:
        return False
    # Step 2: first run of this object
    if last_processed_marker is None:
        return True
    # Step 3: markers only grow, so "greater" means "changed"
    return source_marker > last_processed_marker

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Freshness log row
# One row per object per cycle. The pipeline appends it to `meta.run_log`; the freshness views read it.

# CELL ********************

def utc_now_text():
    """The current UTC time as text. Example: "2026-11-03 06:02:30"."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def describe_error(error):
    """The real reason of a failure, short enough for a log column.

    Example: describe_error(ValueError("no rows")) -> "ValueError: no rows"
    """
    text = type(error).__name__ + ": " + str(error)
    return text[:500]


def freshness_row(cycle_id, object_name, status, reason, source_marker, logged_at):
    """One freshness log row as a dict.

    Example: freshness_row("run-01", "gold.fact_workcentre_day", "skipped", "no Silver change",
                           "2026-11-03 06:01:25", "2026-11-03 06:02:30")
             -> {"cycle_id": "run-01", ..., "status": "skipped", ...}
    """
    if status not in VALID_STATUSES:
        raise ValueError("status must be one of " + ", ".join(VALID_STATUSES) + ", got " + str(status))
    return {
        "cycle_id": cycle_id,
        "object_name": object_name,
        "status": status,
        "reason": reason,
        "source_marker": "" if source_marker is None else str(source_marker),
        "logged_at": logged_at,
    }

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Hours helpers
# SAP keeps time amounts as text with a unit. Gold turns them into hours.

# CELL ********************

def to_hours(amount, unit):
    """Column: an SAP time amount in hours. An unknown unit gives NULL, so it is not summed.

    Example: (90, "MIN") -> 1.5; (2.5, "H") -> 2.5; (3, "") -> NULL
    """
    value = amount.cast("double")
    clean_unit = F.upper(F.trim(unit))
    return F.when(clean_unit == "H", value).when(clean_unit == "MIN", value / 60.0)


def is_reversal(reversed_counter):
    """Column: True when the row cancels an earlier confirmation (AFRU.STZHL points to it).

    Example: "00000002" -> True; "00000000" -> False; "" -> False
    """
    counter = F.coalesce(F.trim(reversed_counter), F.lit(""))
    return ~counter.isin("", "00000000")


def sap_date(text):
    """Column: an SAP date (yyyyMMdd text) as a date. Example: "20261102" -> 2026-11-02."""
    return F.to_date(text, "yyyyMMdd")

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Actual hours from confirmations
# Input: the Silver view `sap.afru` (AFRU columns, renamed only).
# 
# - A reversal row counts negative, so an original and its reversal on the same day net to zero.
# - A late posting (entered days after AFRU.BUDAT) still counts on its posting date.

# CELL ********************

def drop_duplicate_confirmations(confirmations):
    """One row per confirmation key (AFRU.RUECK + AFRU.RMZHL), so a replayed package never counts twice.

    Example: two identical rows 0000004712 / 00000001 -> one row
    """
    return confirmations.dropDuplicates(["confirmation_number", "confirmation_counter"])


def signed_actual_hours():
    """Column: the hours of a confirmation, negative for a reversal row.

    Example: 90 MIN -> 1.5; the same row as a reversal -> -1.5
    """
    hours = to_hours(F.col("actual_work"), F.col("actual_work_unit"))
    return F.when(is_reversal(F.col("reversed_counter")), -hours).otherwise(hours)


def aggregate_actual_hours(confirmations):
    """Actual hours per production day, plant and work centre.

    Example: 2.5 H + 90 MIN - 90 MIN (reversal) on 2026-11-02, PL01, ASM01 -> 2.5
    """
    # Step 1: one row per confirmation key
    unique_rows = drop_duplicate_confirmations(confirmations)
    # Step 2: hours per row, negative for a reversal
    with_hours = unique_rows.select(
        sap_date(F.col("posting_date")).alias("production_day"),
        F.col("plant"),
        F.col("work_centre"),
        signed_actual_hours().alias("actual_hours"),
    )
    # Step 3: sum per grain
    return with_hours.groupBy(GRAIN).agg(F.sum("actual_hours").alias("actual_hours"))

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Planned hours from operations
# Input: the Silver operations (order, operation, work centre, plant and the AFVV planning fields).
# A base quantity of zero is read as one, the SAP default.

# CELL ********************

def safe_base_quantity(base_quantity):
    """Column: the base quantity, with 0 or blank read as 1. Example: "0" -> 1.0; "2" -> 2.0."""
    value = base_quantity.cast("double")
    return F.when(value > 0, value).otherwise(F.lit(1.0))


def planned_operation_hours():
    """Column: planned hours of one operation = standard value x quantity / base quantity.

    Example: 30 MIN x 10 / 1 -> 5.0; 0.5 H x 4 / 2 -> 1.0
    """
    quantity = F.col("operation_quantity").cast("double")
    per_unit = F.col("standard_value").cast("double") / safe_base_quantity(F.col("base_quantity"))
    return to_hours(per_unit * quantity, F.col("standard_value_unit"))


def aggregate_planned_hours(operations):
    """Planned hours per scheduled start day, plant and work centre.

    Example: operations of 5.0 h and 1.0 h on 2026-11-02, PL01, ASM01 -> 6.0
    """
    # Step 1: hours per operation, on its scheduled start day
    with_hours = operations.select(
        sap_date(F.col("scheduled_start_date")).alias("production_day"),
        F.col("plant"),
        F.col("work_centre"),
        planned_operation_hours().alias("planned_hours"),
    )
    # Step 2: sum per grain
    return with_hours.groupBy(GRAIN).agg(F.sum("planned_hours").alias("planned_hours"))

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Target hours from the workbook
# The workbook has one column per weekday. Gold unpivots it to one row per weekday and joins on the day's weekday.

# CELL ********************

def unpivot_targets(targets):
    """One row per plant, work centre and weekday. Blank weekdays are dropped.

    Example: PL01 / ASM01 with Mon = "8" and Sat = "" -> (PL01, ASM01, Mon, 8.0); no Sat row
    """
    # Step 1: one small frame per weekday column
    parts = []
    for weekday in WEEKDAYS:
        part = targets.select(
            F.col("Plant").alias("plant"),
            F.col("WorkCentre").alias("work_centre"),
            F.lit(weekday).alias("weekday"),
            F.col(weekday).cast("double").alias("target_hours"),
        )
        parts.append(part)
    # Step 2: stack them
    stacked = parts[0]
    for part in parts[1:]:
        stacked = stacked.unionByName(part)
    # Step 3: a blank cell is "no target", not zero
    return stacked.where(F.col("target_hours").isNotNull())


def add_target_hours(grain_rows, weekday_targets):
    """Add target hours to each day, plant and work centre row, matched on the day's weekday.

    Example: 2026-11-02 (a Monday), PL01, ASM01 + target Mon = 8.0 -> target_hours 8.0
    """
    with_weekday = grain_rows.withColumn("weekday", F.date_format(F.col("production_day"), "EEE"))
    joined = with_weekday.join(weekday_targets, ["plant", "work_centre", "weekday"], "left")
    return joined.drop("weekday")

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Gold fact
# The grain is every day, plant and work centre that has actual or planned hours.

# CELL ********************

def finish_gold_columns(rows):
    """Zero for missing hours, two decimals, a model key, a fixed column order.

    Example: PL01 / PCK01 with planned 2.0 and no actual -> actual_hours 0.0, work_centre_key "PL01|PCK01"
    """
    finished = rows.select(
        F.col("production_day"),
        F.col("plant"),
        F.col("work_centre"),
        F.concat_ws("|", F.col("plant"), F.col("work_centre")).alias("work_centre_key"),
        F.round(F.coalesce(F.col("actual_hours"), F.lit(0.0)), 2).alias("actual_hours"),
        F.round(F.coalesce(F.col("planned_hours"), F.lit(0.0)), 2).alias("planned_hours"),
        F.round(F.coalesce(F.col("target_hours"), F.lit(0.0)), 2).alias("target_hours"),
    )
    return finished.orderBy(GRAIN)


def build_workcentre_day(confirmations, operations, targets):
    """The Gold fact: actual, planned and target hours per day x plant x work centre.

    Example: see the tests; 2026-11-02, PL01, ASM01 -> actual 5.5, planned 6.0, target 8.0
    """
    # Step 1: actual and planned hours on the same grain
    actual = aggregate_actual_hours(confirmations)
    planned = aggregate_planned_hours(operations)
    # Step 2: keep every row that has either of them
    grain_rows = actual.join(planned, GRAIN, "full_outer")
    # Step 3: add the targets and tidy up
    with_targets = add_target_hours(grain_rows, unpivot_targets(targets))
    return finish_gold_columns(with_targets)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Refresh with gate and logging
# The one function the cycle calls. It never raises: a failure becomes a `failed` row with the real reason.

# CELL ********************

def refresh_with_logging(cycle_id, source_marker, last_marker, refresh_fn, logged_at=None):
    """Run refresh_fn only when Silver changed, and return the freshness row of this cycle.

    Example: refresh_with_logging("run-04", "2026-11-03 06:25:00", "2026-11-03 06:25:00", build)
             -> status "skipped", reason "no Silver change", and build is not called
    """
    logged_at = logged_at or utc_now_text()
    # Step 1: without a marker we cannot tell; say so instead of skipping in silence
    if source_marker is None:
        reason = "no Silver change marker: cannot tell whether Silver changed"
        return freshness_row(cycle_id, GOLD_OBJECT, "failed", reason, source_marker, logged_at)
    # Step 2: the change gate
    if not has_input_changed(source_marker, last_marker):
        return freshness_row(cycle_id, GOLD_OBJECT, "skipped", "no Silver change", source_marker, logged_at)
    # Step 3: refresh, and keep the real reason if it fails
    try:
        refresh_fn()
    except Exception as error:
        return freshness_row(cycle_id, GOLD_OBJECT, "failed", describe_error(error), source_marker, logged_at)
    return freshness_row(cycle_id, GOLD_OBJECT, "refreshed", "", source_marker, logged_at)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

# fabric-only
def refresh_gold_table():
    """Read Silver and the raw targets, rebuild the Gold fact, overwrite the table."""
    confirmations = spark.read.table(silver_schema + ".afru")
    operations = spark.read.table(silver_schema + ".operations")
    targets = spark.read.table(targets_table)
    gold = build_workcentre_day(confirmations, operations, targets)
    gold.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(gold_table)


# fabric-only
def gold_content_value():
    """A checksum of the Gold fact: total actual, planned and target hours, as text with 4 decimals.

    The cycle stamps it on the Gold log row: when it does not change, the refresh brought nothing new (sql/05_sla_measures.sql).
    """
    totals = spark.read.table(gold_table).agg(
        F.sum(F.col("actual_hours") + F.col("planned_hours") + F.col("target_hours")).alias("total")
    ).first()
    return "%.4f" % (totals["total"] or 0.0)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

# fabric-only
row = refresh_with_logging(
    cycle_id,
    marker_or_none(source_marker),
    marker_or_none(last_marker),
    refresh_gold_table,
)
# The checksum goes with a refresh only; a skipped or failed row carries the previous one over
row["content_value"] = gold_content_value() if row["status"] == "refreshed" else ""
notebookutils.notebook.exit(json.dumps(row))

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
