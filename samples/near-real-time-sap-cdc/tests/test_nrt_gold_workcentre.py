"""Gold: actual, planned and target hours per day x plant x work centre, reversals and late postings included."""

from datetime import date

import pytest
from pyspark.sql.types import StringType, StructField, StructType

CONFIRMATION_COLUMNS = [
    "confirmation_number", "confirmation_counter", "order_number", "operation_number", "work_centre",
    "plant", "actual_work", "actual_work_unit", "posting_date", "entry_date", "reversal_flag",
    "reversed_counter",
]


def as_tuples(df):
    """Gold rows as plain tuples, in Gold order."""
    rows = df.collect()
    return [
        (row["production_day"], row["plant"], row["work_centre"], row["work_centre_key"],
         row["actual_hours"], row["planned_hours"], row["target_hours"])
        for row in rows
    ]


def test_gold_fact_is_correct(gold_nb, confirmations, operations, targets):
    gold = gold_nb.build_workcentre_day(confirmations, operations, targets)
    assert as_tuples(gold) == [
        (date(2026, 11, 2), "PL01", "ASM01", "PL01|ASM01", 5.5, 6.0, 8.0),
        (date(2026, 11, 2), "PL01", "PNT01", "PL01|PNT01", 3.25, 3.0, 4.0),
        (date(2026, 11, 3), "PL01", "ASM01", "PL01|ASM01", 1.5, 6.0, 8.0),
        (date(2026, 11, 3), "PL01", "PCK01", "PL01|PCK01", 0.0, 2.0, 0.0),
        (date(2026, 11, 3), "PL02", "ASM01", "PL02|ASM01", 7.5, 8.0, 7.5),
    ]


def test_same_day_reversal_nets_to_zero(gold_nb, spark):
    rows = [
        ("0000004711", "00000002", "000001000101", "0010", "ASM01", "PL01", "90", "MIN", "20261102", "20261102", "X", "00000000"),
        ("0000004711", "00000003", "000001000101", "0010", "ASM01", "PL01", "90", "MIN", "20261102", "20261102", "", "00000002"),
    ]
    confirmations = spark.createDataFrame(rows, CONFIRMATION_COLUMNS)
    actual = gold_nb.aggregate_actual_hours(confirmations).collect()
    assert len(actual) == 1
    assert actual[0]["actual_hours"] == 0.0


def test_reversal_on_a_later_day_is_negative_on_that_day(gold_nb, confirmations):
    # The 2.5 h of 2026-11-02 is cancelled on 2026-11-03: Tuesday shows 4.0 - 2.5.
    actual = gold_nb.aggregate_actual_hours(confirmations)
    tuesday = actual.where("production_day = '2026-11-03' AND plant = 'PL01' AND work_centre = 'ASM01'").collect()
    assert tuesday[0]["actual_hours"] == pytest.approx(1.5)


def test_late_posting_counts_on_its_posting_date_and_duplicates_once(gold_nb, confirmations):
    # 0000004712 / 00000001 was entered on 2026-11-04 for 2026-11-02, and arrives twice.
    unique = gold_nb.drop_duplicate_confirmations(confirmations)
    assert unique.where("confirmation_number = '0000004712'").count() == 1
    monday = gold_nb.aggregate_actual_hours(confirmations).where(
        "production_day = '2026-11-02' AND plant = 'PL01' AND work_centre = 'ASM01'"
    ).collect()
    assert monday[0]["actual_hours"] == pytest.approx(5.5)


def test_empty_confirmations_still_give_planned_rows(gold_nb, spark, operations, targets):
    schema = StructType([StructField(name, StringType()) for name in CONFIRMATION_COLUMNS])
    empty = spark.createDataFrame([], schema)
    gold = gold_nb.build_workcentre_day(empty, operations, targets)
    rows = as_tuples(gold)
    assert len(rows) == 5
    assert all(row[4] == 0.0 for row in rows)
    assert sum(row[5] for row in rows) == pytest.approx(25.0)


def test_targets_unpivot_drops_blank_weekdays(gold_nb, targets):
    weekday_targets = gold_nb.unpivot_targets(targets)
    # 3 work centres x 5 weekdays with a value; Sat and Sun are blank.
    assert weekday_targets.count() == 15
    friday = weekday_targets.where("plant = 'PL01' AND work_centre = 'ASM01' AND weekday = 'Fri'").collect()
    assert friday[0]["target_hours"] == 6.0


def test_unknown_time_unit_is_not_summed(gold_nb, spark):
    rows = [
        ("0000009001", "00000001", "000001000201", "0010", "ASM01", "PL01", "2", "H", "20261102", "20261102", "", "00000000"),
        ("0000009002", "00000001", "000001000201", "0010", "ASM01", "PL01", "5", "", "20261102", "20261102", "", "00000000"),
    ]
    confirmations = spark.createDataFrame(rows, CONFIRMATION_COLUMNS)
    actual = gold_nb.aggregate_actual_hours(confirmations).collect()
    assert actual[0]["actual_hours"] == 2.0
