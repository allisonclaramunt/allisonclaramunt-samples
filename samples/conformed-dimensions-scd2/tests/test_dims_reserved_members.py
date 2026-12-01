"""-1 "Not available" versus -2 "Not assigned": the reserved rows and the link decisions."""

import datetime

import pytest

from dims_sample_data import load_library, sample_dimensions, versions_of


@pytest.fixture(scope="module")
def lib(load_notebook):
    return load_library(load_notebook)


@pytest.fixture(scope="module")
def dims(spark, load_notebook):
    return sample_dimensions(spark, load_notebook)


@pytest.fixture(scope="module")
def countries(spark):
    return spark.createDataFrame(
        [(101, "AT"), (102, "DE"), (-1, "-1"), (-2, "-2")],
        "member_key long, CountryCode string",
    )


def link_keys(spark, lib, countries, codes, is_mandatory, none_codes=()):
    rows = spark.createDataFrame([(str(i), code) for i, code in enumerate(codes)], "row_id string, LAND1 string")
    linked = lib.link_dimension(rows, "LAND1", countries, "CountryCode", "CountryKey", is_mandatory, none_codes)
    return [r["CountryKey"] for r in sorted(linked.collect(), key=lambda r: int(r["row_id"]))]


def test_optional_link_empty_is_not_assigned(spark, lib, countries):
    # found, blank, NULL, not found
    keys = link_keys(spark, lib, countries, ["AT", "", None, "XX"], is_mandatory=False)
    assert keys == [101, -2, -2, -1]


def test_mandatory_link_never_gets_minus_two(spark, lib, countries):
    keys = link_keys(spark, lib, countries, ["DE", "", None, "XX"], is_mandatory=True)
    assert keys == [102, -1, -1, -1]


def test_confirmed_none_code_counts_as_empty(spark, lib, countries):
    keys = link_keys(spark, lib, countries, ["NONE", "TBD"], is_mandatory=False, none_codes=["NONE"])
    # "NONE" is confirmed by the source; "TBD" is an unconfirmed placeholder, so any doubt means -1
    assert keys == [-2, -1]


def test_a_reserved_code_in_the_source_is_not_a_member(spark, lib, countries):
    # The link only matches real members, never the reserved rows themselves
    keys = link_keys(spark, lib, countries, ["-2"], is_mandatory=False)
    assert keys == [-1]


def test_mandatory_blanks_are_reported(spark, lib):
    rows = spark.createDataFrame([("AT",), ("",), (None,)], "LAND1 string")
    assert lib.warn_if_empty_mandatory_codes(rows, "LAND1") == 2


def test_every_dimension_has_both_reserved_rows(dims):
    for dimension, code_column, name_column in [
        (dims[0], "CountryCode", "LANDX"),
        (dims[1], "CustomerCode", "NAME1"),
    ]:
        reserved = {r["member_key"]: r for r in dimension.filter("member_key < 0").collect()}
        assert sorted(reserved) == [-2, -1]
        assert reserved[-1][name_column] == "Not available"
        assert reserved[-2][name_column] == "Not assigned"
        assert reserved[-1][code_column] == "-1"
        for row in reserved.values():
            assert row["version_key"] == row["member_key"]
            assert row["valid_from"] == datetime.date(1900, 1, 1)
            assert row["valid_to"] == datetime.date(9999, 12, 31)
            assert row["is_current"] is True


def test_reserved_customers_link_to_reserved_countries(dims):
    _, customer_dim = dims
    reserved = {r["member_key"]: r["CountryKey"] for r in customer_dim.filter("member_key < 0").collect()}
    assert reserved == {-1: -1, -2: -2}


def test_customer_country_links(dims):
    country_dim, customer_dim = dims
    austria = versions_of(country_dim, "CountryCode", "AT")[0]["member_key"]
    # Found: the country's member key on every version
    assert {r["CountryKey"] for r in versions_of(customer_dim, "CustomerCode", "0000100023")} == {austria}
    # One-time customer, LAND1 blank: the source says none -> -2
    assert [r["CountryKey"] for r in versions_of(customer_dim, "CustomerCode", "0000100025")] == [-2]
    # LAND1 "XX" is not a known country -> -1
    assert [r["CountryKey"] for r in versions_of(customer_dim, "CustomerCode", "0000100026")] == [-1, -1]


def test_unknown_country_warns_but_does_not_stop(load_notebook, dims, lib):
    _, customer_dim = dims
    result = lib.check_link_found(customer_dim, "CountryKey")
    # Both versions of 0000100026
    assert result == {"check": "link_found_CountryKey", "severity": "warn", "failing": 2, "passed": False}
    lib.stop_on_failed_checks([result])
