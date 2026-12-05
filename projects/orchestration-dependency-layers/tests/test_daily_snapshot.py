"""Daily snapshot: the day comes from the data, the predicate covers one day, a rerun replaces that day."""

import datetime

import pytest
from pyspark.sql import functions as F

from orchestration_sample_data import (
    SNAPSHOT_NOTEBOOK,
    STOCK_DAILY_SCHEMA,
    STOCK_SOURCE_SCHEMA,
    read_sap_csv,
    sorted_rows,
)

DAY = datetime.date(2026, 3, 14)
COLUMNS = ["snapshot_date", "source_system", "WERKS", "MATNR", "LGORT", "LABST", "SPEME", "MEINS"]


@pytest.fixture(scope="module")
def nb(load_notebook):
    return load_notebook(SNAPSHOT_NOTEBOOK)


@pytest.fixture(scope="module")
def source_df(spark):
    return read_sap_csv(spark, "stock_source_today.csv", STOCK_SOURCE_SCHEMA)


@pytest.fixture(scope="module")
def history_df(spark):
    return read_sap_csv(spark, "stock_daily_history.csv", STOCK_DAILY_SCHEMA)


def rows_of_day(df, day):
    """The rows of one snapshot day, sorted."""
    return sorted_rows(df.filter(F.col("snapshot_date") == F.lit(day)), COLUMNS)


def test_snapshot_date_is_the_day_of_the_data(nb, source_df):
    assert nb.pick_snapshot_date(source_df) == DAY


def test_batch_with_two_days_is_refused(nb, source_df):
    other_day = source_df.limit(1).withColumn("data_date", F.lit(datetime.date(2026, 3, 13)))
    with pytest.raises(nb.SnapshotDateError) as error:
        nb.pick_snapshot_date(source_df.unionByName(other_day))
    assert "2026-03-13, 2026-03-14" in str(error.value)


def test_empty_batch_is_refused(nb, source_df):
    with pytest.raises(nb.SnapshotDateError):
        nb.pick_snapshot_date(source_df.limit(0))


def test_predicate_text(nb):
    assert nb.replace_where_predicate(DAY) == "snapshot_date = '2026-03-14'"


def test_predicate_refuses_timestamps_and_text(nb):
    with pytest.raises(TypeError):
        nb.replace_where_predicate(datetime.datetime(2026, 3, 14, 6, 30))
    with pytest.raises(TypeError):
        nb.replace_where_predicate("2026-03-14")


def test_predicate_selects_exactly_one_day(nb, history_df):
    # The 03-13 predicate matches the 5 rows of that day and nothing of 03-12
    predicate = nb.replace_where_predicate(datetime.date(2026, 3, 13))
    selected = history_df.filter(F.expr(predicate))
    assert selected.count() == 5
    assert selected.select("snapshot_date").distinct().collect()[0][0] == datetime.date(2026, 3, 13)


def test_daily_snapshot_keeps_every_row_of_the_day(nb, source_df):
    day_rows = nb.build_daily_snapshot(source_df, DAY)
    expected = source_df.withColumn("snapshot_date", F.lit(DAY))
    assert day_rows.count() == 6
    assert rows_of_day(day_rows, DAY) == sorted_rows(expected, COLUMNS)
    assert sorted(day_rows.columns) == sorted(COLUMNS)


def test_write_adds_the_day_and_leaves_other_days_alone(nb, source_df, history_df):
    predicate = nb.replace_where_predicate(DAY)
    after = nb.table_after_replace_where(history_df, nb.build_daily_snapshot(source_df, DAY), predicate)
    # Earlier days are exactly as before
    for day in (datetime.date(2026, 3, 12), datetime.date(2026, 3, 13)):
        assert rows_of_day(after, day) == rows_of_day(history_df, day)
    # The new day holds the 6 source rows
    assert len(rows_of_day(after, DAY)) == 6


def test_rerun_of_the_same_day_gives_the_same_table(nb, source_df, history_df):
    predicate = nb.replace_where_predicate(DAY)
    day_rows = nb.build_daily_snapshot(source_df, DAY)
    once = nb.table_after_replace_where(history_df, day_rows, predicate)
    twice = nb.table_after_replace_where(once, day_rows, predicate)
    assert twice.count() == once.count()
    assert sorted_rows(twice, COLUMNS) == sorted_rows(once, COLUMNS)


def test_rerun_with_corrected_data_replaces_instead_of_appending(nb, source_df, history_df):
    predicate = nb.replace_where_predicate(DAY)
    first = nb.table_after_replace_where(history_df, nb.build_daily_snapshot(source_df, DAY), predicate)
    # The corrected batch has one row less
    corrected_source = source_df.filter(F.col("LGORT") != "0002")
    second = nb.table_after_replace_where(first, nb.build_daily_snapshot(corrected_source, DAY), predicate)
    assert len(rows_of_day(second, DAY)) == 5


def test_duplicate_source_keys_are_refused(nb, source_df):
    with pytest.raises(nb.DuplicateKeyError):
        nb.build_daily_snapshot(source_df.unionByName(source_df.limit(1)), DAY)
