# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {}
# META }

# MARKDOWN ********************

# # nb_write_snapshot
# Writes the daily stock snapshot (SAP MARD fields) one day at a time, never by rewriting history.
# 
# - **Daily snapshot:** every row of the day, written with a Delta `replaceWhere` on the snapshot date. A rerun replaces that day; every other day stays untouched.
# - **Incremental snapshot:** only the rows that changed since the day before (new, changed or gone keys), written the same way. The state on any day is the latest stored row per key.
# - **Snapshot date** is the day of the SAP data, not the day of the run, so a late run or a rerun cannot give yesterday's data today's date.
# - The functions decide which rows and which predicate; only the last cells touch Delta.

# PARAMETERS CELL ********************

source_table = "lh_silver.sap.mard_stock"
daily_snapshot_table = "lh_gold.snapshot.stock_daily"
change_snapshot_table = "lh_gold.snapshot.stock_changes"

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Columns and errors

# CELL ********************

import datetime

from pyspark.sql import Window
from pyspark.sql import functions as F

SNAPSHOT_KEY_COLUMNS = ["source_system", "WERKS", "MATNR", "LGORT"]
SNAPSHOT_VALUE_COLUMNS = ["LABST", "SPEME", "MEINS"]


class SnapshotDateError(ValueError):
    """The source batch does not name exactly one data day."""


class DuplicateKeyError(ValueError):
    """The source batch holds a key more than once."""

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Snapshot date and write predicate

# CELL ********************

def pick_snapshot_date(source_df, date_column="data_date"):
    """The snapshot date is the day of the SAP data in the batch, not the run day.

    Example: every row has data_date 2026-03-14 -> datetime.date(2026, 3, 14).
    An empty batch or a batch with two days is an error, never a guess.
    """
    # Step 1: the distinct data days in the batch
    days = []
    for row in source_df.select(date_column).distinct().collect():
        days.append(row[date_column])
    # Step 2: an empty batch would write an empty day (or mark every key as gone)
    if not days:
        raise SnapshotDateError("The source batch is empty: there is no day to snapshot.")
    # Step 3: one batch, one day
    if len(days) > 1:
        names = ", ".join(sorted(str(day) for day in days))
        raise SnapshotDateError("The source batch holds several data days: " + names)
    return days[0]


def replace_where_predicate(snapshot_date):
    """The Delta replaceWhere condition that limits a write to one snapshot day.

    Example: datetime.date(2026, 3, 14) -> "snapshot_date = '2026-03-14'"
    """
    # A timestamp would make "the day" ambiguous, so only a plain date is accepted
    if isinstance(snapshot_date, datetime.datetime) or not isinstance(snapshot_date, datetime.date):
        raise TypeError("snapshot_date must be a datetime.date, got {!r}".format(snapshot_date))
    return "snapshot_date = '{}'".format(snapshot_date.isoformat())


def table_after_replace_where(table_df, new_rows_df, predicate):
    """What a Delta table holds after a replaceWhere write, so the write can be checked locally.

    Example: days 03-12 and 03-13 stored, write 03-13 again
             -> day 03-12 as before, day 03-13 = the new rows only.
    """
    # Step 1: rows outside the predicate stay as they are
    kept = table_df.filter(~F.expr(predicate))
    # Step 2: the predicate's day is exactly the new rows
    return kept.unionByName(new_rows_df)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Daily snapshot

# CELL ********************

def find_duplicate_keys(df, key_columns):
    """Keys that appear more than once, with their count.

    Example: PL01 / 000000000000100023 / 0001 twice -> one row with row_count 2.
    """
    counts = df.groupBy(*key_columns).agg(F.count("*").alias("row_count"))
    return counts.filter(F.col("row_count") > 1)


def check_unique_keys(df, key_columns):
    """Raise DuplicateKeyError when a key appears twice, so a day is never counted double.

    Example: a source batch with the same MARD key twice -> error.
    """
    duplicates = find_duplicate_keys(df, key_columns).limit(5).collect()
    if duplicates:
        raise DuplicateKeyError(
            "Duplicate keys in the source batch, for example: {}".format(duplicates[0].asDict())
        )


def build_daily_snapshot(source_df, snapshot_date):
    """Every source row of one day, as stored in the daily snapshot.

    Example: 6 source rows of 2026-03-14 -> 6 rows with snapshot_date 2026-03-14.
    """
    # Step 1: one row per key
    check_unique_keys(source_df, SNAPSHOT_KEY_COLUMNS)
    # Step 2: the snapshot columns plus the day
    columns = SNAPSHOT_KEY_COLUMNS + SNAPSHOT_VALUE_COLUMNS
    return source_df.select(*columns).withColumn("snapshot_date", F.lit(snapshot_date))

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Incremental snapshot
# The table stores a row only on the day a key is new, changes or disappears (`is_deleted = 'X'`). Changes are measured against the state *before* the day, so a rerun of the same day finds the same rows.

# CELL ********************

def add_row_hash(df, value_columns):
    """Add row_hash, a fingerprint of the value columns, so a change is one comparison.

    Example: LABST 110.000 and 120.000 -> two different hashes.
    """
    parts = []
    for column in value_columns:
        parts.append(F.coalesce(F.col(column).cast("string"), F.lit("")))
    return df.withColumn("row_hash", F.sha2(F.concat_ws("||", *parts), 256))


def state_as_of(history_df, as_of_date, key_columns):
    """The latest stored row per key on or before a day, without keys marked as gone.

    Example: rows on 03-10 and 03-12 for one key, as of 03-11 -> the 03-10 row.
    """
    # Step 1: nothing after the day counts
    up_to_day = history_df.filter(F.col("snapshot_date") <= F.lit(as_of_date))
    # Step 2: newest row per key first
    newest_first = Window.partitionBy(*key_columns).orderBy(F.col("snapshot_date").desc())
    ranked = up_to_day.withColumn("_rank", F.row_number().over(newest_first))
    latest = ranked.filter(F.col("_rank") == 1).drop("_rank")
    # Step 3: a key whose latest row says "gone" is not in the state
    return latest.filter(~F.col("is_deleted").eqNullSafe("X"))


def state_before(history_df, snapshot_date, key_columns):
    """The state on the day before a snapshot day.

    Example: snapshot_date 2026-03-14 -> state as of 2026-03-13.
    """
    return state_as_of(history_df, snapshot_date - datetime.timedelta(days=1), key_columns)


def find_changed_rows(today_df, previous_df, key_columns, value_columns):
    """Rows of today that are new or whose values differ from the previous state.

    Example: same LABST as before -> left out; a new storage location -> kept.
    """
    # Step 1: fingerprint both sides
    today = add_row_hash(today_df, value_columns)
    previous = add_row_hash(previous_df, value_columns)
    previous = previous.select(*key_columns, F.col("row_hash").alias("previous_hash"))
    # Step 2: match each of today's rows with its previous version, if any
    joined = today.join(previous, on=key_columns, how="left")
    # Step 3: keep new keys and changed values
    is_new = F.col("previous_hash").isNull()
    is_changed = F.col("row_hash") != F.col("previous_hash")
    changed = joined.filter(is_new | is_changed)
    return changed.select(*key_columns, *value_columns)


def find_deleted_rows(today_df, previous_df, key_columns, value_columns):
    """Keys of the previous state that are gone today, with their last values.

    Example: PL02 / 000000000000200099 missing today -> one row, is_deleted 'X'.
    """
    today_keys = today_df.select(*key_columns)
    gone = previous_df.join(today_keys, on=key_columns, how="left_anti")
    return gone.select(*key_columns, *value_columns).withColumn("is_deleted", F.lit("X"))


def build_incremental_snapshot(today_df, history_df, snapshot_date, key_columns, value_columns):
    """Only the rows to store for one day: new, changed and gone keys.

    Example: 6 rows today, 1 changed, 1 new, 1 gone -> 3 rows dated snapshot_date.
    """
    # Step 1: one row per key today
    check_unique_keys(today_df, key_columns)
    # Step 2: compare with the state before the day, never with the day itself
    previous = state_before(history_df, snapshot_date, key_columns)
    # Step 3: new and changed rows, then keys that are gone
    changed = find_changed_rows(today_df, previous, key_columns, value_columns)
    changed = changed.withColumn("is_deleted", F.lit(""))
    deleted = find_deleted_rows(today_df, previous, key_columns, value_columns)
    # Step 4: the day's rows in the table's column order
    day_rows = changed.unionByName(deleted).withColumn("snapshot_date", F.lit(snapshot_date))
    return day_rows.select("snapshot_date", *key_columns, *value_columns, "is_deleted")

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Write in Fabric
# Both writes replace one day only. `replaceWhere` also removes rows a first run wrote that a corrected rerun no longer finds, which a `MERGE` would leave behind.

# CELL ********************

# fabric-only
# Step 1: read today's batch and fix the day from the data itself
source_df = spark.read.table(source_table)
snapshot_date = pick_snapshot_date(source_df)
predicate = replace_where_predicate(snapshot_date)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

# fabric-only
# Step 2: the daily snapshot, one day replaced
daily_rows = build_daily_snapshot(source_df, snapshot_date)
(
    daily_rows.write.format("delta")
    .mode("overwrite")
    .option("replaceWhere", predicate)
    .saveAsTable(daily_snapshot_table)
)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

# fabric-only
# Step 3: the incremental snapshot, only the day's changed rows
history_df = spark.read.table(change_snapshot_table)
change_rows = build_incremental_snapshot(
    source_df, history_df, snapshot_date, SNAPSHOT_KEY_COLUMNS, SNAPSHOT_VALUE_COLUMNS
)
# Materialise before writing: the rows are computed from the same table they are written to
change_rows = change_rows.cache()
change_rows.count()
(
    change_rows.write.format("delta")
    .mode("overwrite")
    .option("replaceWhere", predicate)
    .saveAsTable(change_snapshot_table)
)
change_rows.unpersist()

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
