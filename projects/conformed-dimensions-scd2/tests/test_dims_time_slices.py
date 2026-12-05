"""Time slices when the master table and its text table both carry history."""

import datetime

import pytest

from dims_sample_data import load_library, sample_dimensions, versions_of

D = datetime.date
HIGH = D(9999, 12, 31)


@pytest.fixture(scope="module")
def lib(load_notebook):
    return load_library(load_notebook)


@pytest.fixture(scope="module")
def dims(spark, load_notebook):
    return sample_dimensions(spark, load_notebook)


def master_versions(spark, lib, rows):
    df = spark.createDataFrame(rows, "LAND1 string, WAERS string, valid_from date")
    return lib.build_scd2_versions(df, ["LAND1"])


def text_versions(spark, lib, rows):
    df = spark.createDataFrame(rows, "LAND1 string, LANDX string, valid_from date")
    return lib.build_scd2_versions(df, ["LAND1"])


def slices(spark, lib, master_rows, text_rows):
    sliced = lib.slice_master_and_text(
        master_versions(spark, lib, master_rows), text_versions(spark, lib, text_rows), ["LAND1"]
    )
    rows = sorted(sliced.collect(), key=lambda r: r["valid_from"])
    return [(r["valid_from"], r["valid_to"], r["WAERS"], r["LANDX"], r["is_current"]) for r in rows]


def test_versions_are_cut_where_either_timeline_changes(spark, lib):
    result = slices(
        spark, lib,
        [("XY", "OLD", D(2020, 1, 1)), ("XY", "NEW", D(2023, 1, 1))],
        [("XY", "First name", D(2021, 6, 1)), ("XY", "Second name", D(2022, 7, 1))],
    )
    assert result == [
        (D(2020, 1, 1), D(2022, 6, 30), "OLD", "First name", False),
        (D(2022, 7, 1), D(2022, 12, 31), "OLD", "Second name", False),
        (D(2023, 1, 1), HIGH, "NEW", "Second name", True),
    ]


def test_a_text_loaded_once_adds_no_cut(spark, lib):
    # The text arrives in 2022, the master exists since 2020: no invented history
    result = slices(spark, lib, [("XY", "EUR", D(2020, 1, 1))], [("XY", "Name", D(2022, 6, 1))])
    assert result == [(D(2020, 1, 1), HIGH, "EUR", "Name", True)]


def test_a_member_without_text_keeps_its_versions(spark, lib):
    result = slices(
        spark, lib,
        [("XY", "OLD", D(2020, 1, 1)), ("XY", "NEW", D(2023, 1, 1))],
        [("ZZ", "Other member", D(2020, 1, 1))],
    )
    assert result == [
        (D(2020, 1, 1), D(2022, 12, 31), "OLD", None, False),
        (D(2023, 1, 1), HIGH, "NEW", None, True),
    ]


def test_text_rows_outside_the_master_are_dropped(spark, lib):
    # A text member with no master member is not a member
    result = slices(spark, lib, [("XY", "EUR", D(2020, 1, 1))], [("XY", "Name", D(2020, 1, 1)), ("ZZ", "Extra", D(2020, 1, 1))])
    assert result == [(D(2020, 1, 1), HIGH, "EUR", "Name", True)]


def test_renamed_country_in_the_sample_dimension(dims):
    country_dim, _ = dims
    versions = versions_of(country_dim, "CountryCode", "CZ")
    assert [(r["valid_from"], r["valid_to"], r["LANDX"]) for r in versions] == [
        (D(2020, 1, 1), D(2022, 6, 30), "Czech Republic"),
        (D(2022, 7, 1), HIGH, "Czechia"),
    ]
    assert len({r["member_key"] for r in versions}) == 1


def test_master_change_keeps_todays_name(dims):
    country_dim, _ = dims
    # HR changes currency in 2023; the name does not change, so it is on both versions
    versions = versions_of(country_dim, "CountryCode", "HR")
    assert [(r["valid_from"], r["WAERS"], r["LANDX"]) for r in versions] == [
        (D(2020, 1, 1), "HRK", "Croatia"),
        (D(2023, 1, 1), "EUR", "Croatia"),
    ]


def test_switzerland_texts_loaded_later_add_no_version(dims):
    country_dim, _ = dims
    versions = versions_of(country_dim, "CountryCode", "CH")
    assert [(r["valid_from"], r["valid_to"], r["LANDX"]) for r in versions] == [
        (D(2020, 1, 1), HIGH, "Switzerland")
    ]
