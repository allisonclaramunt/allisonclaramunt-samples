"""Incremental snapshot: only new, changed and gone keys are stored, and a rerun gives the same rows."""

import datetime
from decimal import Decimal

import pytest
from pyspark.sql import functions as F

from orchestration_sample_data import (
    SNAPSHOT_NOTEBOOK,
    STOCK_CHANGE_SCHEMA,
    STOCK_SOURCE_SCHEMA,
    read_sap_csv,
    sorted_rows,
)

DAY = datetime.date(2026, 3, 14)
KEYS = ["source_system", "WERKS", "MATNR", "LGORT"]
VALUES = ["LABST", "SPEME", "MEINS"]
COLUMNS = ["snapshot_date"] + KEYS + VALUES + ["is_deleted"]


@pytest.fixture(scope="module")
def nb(load_notebook):
    return load_notebook(SNAPSHOT_NOTEBOOK)


@pytest.fixture(scope="module")
def today_df(spark):
    return read_sap_csv(spark, "stock_source_today.csv", STOCK_SOURCE_SCHEMA)


@pytest.fixture(scope="module")
def history_df(spark):
    return read_sap_csv(spark, "stock_change_history.csv", STOCK_CHANGE_SCHEMA)


def day_rows_for(nb, today_df, history_df):
    """The rows the incremental snapshot stores for DAY."""
    return nb.build_incremental_snapshot(today_df, history_df, DAY, KEYS, VALUES)


def write_day(nb, history_df, day_rows):
    """The change table after the replaceWhere write of DAY."""
    return nb.table_after_replace_where(history_df, day_rows, nb.replace_where_predicate(DAY))


def test_only_new_changed_and_gone_keys_are_stored(nb, today_df, history_df):
    found = sorted_rows(day_rows_for(nb, today_df, history_df), COLUMNS)
    assert found == sorted([
        # Changed: LABST 110.000 -> 120.000
        (DAY, "SYS_A", "PL01", "000000000000100023", "0001", Decimal("120.000"), Decimal("0.000"), "ST", ""),
        # New key: a material that was never stored
        (DAY, "SYS_A", "PL01", "000000000000100051", "0001", Decimal("10.000"), Decimal("0.000"), "ST", ""),
        # Changed: LABST 1.000 -> 0.000 (a SYS_B only material)
        (DAY, "SYS_B", "PL02", "000000000000200011", "0001", Decimal("0.000"), Decimal("2.000"), "KG", ""),
        # Gone today: marked, with its last known values
        (DAY, "SYS_B", "PL02", "000000000000200099", "0001", Decimal("4.000"), Decimal("0.000"), "KG", "X"),
    ], key=str)


def test_unchanged_keys_are_not_rewritten(nb, today_df, history_df):
    stored = day_rows_for(nb, today_df, history_df)
    unchanged = stored.filter((F.col("WERKS") == "PL01") & (F.col("LGORT") == "0002"))
    assert unchanged.count() == 0


def test_rerun_of_the_same_day_gives_the_same_rows(nb, today_df, history_df):
    # First run, then a rerun against the table the first run left behind
    first_rows = day_rows_for(nb, today_df, history_df)
    after_first = write_day(nb, history_df, first_rows)
    second_rows = day_rows_for(nb, today_df, after_first)
    assert sorted_rows(second_rows, COLUMNS) == sorted_rows(first_rows, COLUMNS)
    # And the table itself does not change
    after_second = write_day(nb, after_first, second_rows)
    assert sorted_rows(after_second, COLUMNS) == sorted_rows(after_first, COLUMNS)


def test_earlier_days_are_untouched(nb, today_df, history_df):
    after = write_day(nb, history_df, day_rows_for(nb, today_df, history_df))
    before_day = after.filter(F.col("snapshot_date") < F.lit(DAY))
    assert sorted_rows(before_day, COLUMNS) == sorted_rows(history_df, COLUMNS)


def test_state_of_the_day_equals_the_source(nb, today_df, history_df):
    # Latest row per key on DAY rebuilds the full day from the change rows
    after = write_day(nb, history_df, day_rows_for(nb, today_df, history_df))
    state = nb.state_as_of(after, DAY, KEYS)
    assert sorted_rows(state, KEYS + VALUES) == sorted_rows(today_df, KEYS + VALUES)


def test_state_as_of_an_earlier_day(nb, history_df):
    # On 03-11 the 03-12 change of PL01 / 0001 has not happened yet
    state = nb.state_as_of(history_df, datetime.date(2026, 3, 11), KEYS)
    row = state.filter((F.col("WERKS") == "PL01") & (F.col("MATNR") == "000000000000100023") & (F.col("LGORT") == "0001"))
    assert row.collect()[0]["LABST"] == Decimal("100.000")
    assert state.count() == 5


def test_first_day_stores_every_row(spark, nb, today_df):
    empty_history = spark.createDataFrame([], STOCK_CHANGE_SCHEMA)
    stored = day_rows_for(nb, today_df, empty_history)
    assert stored.count() == 6
    assert stored.filter(F.col("is_deleted") == "X").count() == 0


def test_gone_key_that_comes_back_is_new_again(spark, nb, today_df, history_df):
    # Store DAY (200099 marked gone), then the key returns the next day
    after = write_day(nb, history_df, day_rows_for(nb, today_df, history_df))
    next_day = DAY + datetime.timedelta(days=1)
    returned_row = (next_day, "SYS_B", "PL02", "000000000000200099", "0001", Decimal("4.000"), Decimal("0.000"), "KG")
    next_source = spark.createDataFrame([returned_row], STOCK_SOURCE_SCHEMA)
    stored = nb.build_incremental_snapshot(next_source, after, next_day, KEYS, VALUES)
    kept = stored.filter(F.col("MATNR") == "000000000000200099").collect()
    assert len(kept) == 1
    assert kept[0]["is_deleted"] == ""
