"""SCD Type 2 versions: back to back, one current version, merged repeats, duplicates, empty input, DQ checks."""

import datetime

import pytest

from dims_sample_data import (
    load_library,
    load_with_library,
    read_sample_csv,
    registered_dq_checks,
    sample_dimensions,
    versions_of,
)

D = datetime.date
HIGH = D(9999, 12, 31)


@pytest.fixture(scope="module")
def lib(load_notebook):
    return load_library(load_notebook)


@pytest.fixture(scope="module")
def dims(spark, load_notebook):
    return sample_dimensions(spark, load_notebook)


def change_rows(spark, rows):
    return spark.createDataFrame(rows, "KUNNR string, ORT01 string, valid_from date")


def periods(versions):
    return [(r["valid_from"], r["valid_to"], r["is_current"]) for r in versions]


def test_versions_are_back_to_back_with_one_current(spark, lib):
    rows = change_rows(spark, [
        ("0000100023", "Vienna", D(2021, 1, 1)),
        ("0000100023", "Graz", D(2023, 5, 1)),
        ("0000100023", "Vienna", D(2024, 9, 1)),
    ])
    versions = sorted(lib.build_scd2_versions(rows, ["KUNNR"]).collect(), key=lambda r: r["valid_from"])
    assert periods(versions) == [
        (D(2021, 1, 1), D(2023, 4, 30), False),
        (D(2023, 5, 1), D(2024, 8, 31), False),
        (D(2024, 9, 1), HIGH, True),
    ]
    assert [r["ORT01"] for r in versions] == ["Vienna", "Graz", "Vienna"]


def test_a_repeated_row_is_not_a_change(spark, lib):
    rows = change_rows(spark, [
        ("0000100024", "Madrid", D(2021, 1, 1)),
        ("0000100024", "Madrid", D(2022, 3, 1)),
    ])
    versions = lib.build_scd2_versions(rows, ["KUNNR"]).collect()
    assert periods(versions) == [(D(2021, 1, 1), HIGH, True)]


def test_blank_and_null_are_different_values(spark, lib):
    rows = change_rows(spark, [
        ("0000100025", None, D(2021, 1, 1)),
        ("0000100025", "", D(2022, 1, 1)),
    ])
    assert lib.build_scd2_versions(rows, ["KUNNR"]).count() == 2


def test_exact_duplicates_collapse(spark, lib):
    rows = change_rows(spark, [
        ("0000100031", "Munich", D(2022, 2, 1)),
        ("0000100031", "Munich", D(2022, 2, 1)),
    ])
    versions = lib.build_scd2_versions(rows, ["KUNNR"]).collect()
    assert len(versions) == 1
    assert versions[0]["is_current"] is True


def test_conflicting_duplicates_stop_the_load(spark, lib):
    # Same customer and start date, two different cities: the checks must catch it
    rows = change_rows(spark, [
        ("0000100031", "Munich", D(2022, 2, 1)),
        ("0000100031", "Hamburg", D(2022, 2, 1)),
    ])
    versions = lib.build_scd2_versions(rows, ["KUNNR"])
    keyed = lib.add_version_key(lib.add_member_key(versions, "KUNNR", True))
    results = {r["check"]: r for r in lib.run_dimension_checks(keyed)}
    assert results["unique_version_key"]["passed"] is False
    assert results["no_gaps_or_overlaps"]["passed"] is False
    with pytest.raises(ValueError, match="unique_version_key"):
        lib.stop_on_failed_checks(list(results.values()))


def test_checks_find_a_gap_and_two_current_versions(spark, lib):
    broken = spark.createDataFrame(
        [
            (1, 11, D(2021, 1, 1), D(2021, 12, 31), False),
            (1, 12, D(2022, 3, 1), HIGH, True),          # gap: 2022-01-01..2022-02-28 missing
            (2, 21, D(2021, 1, 1), HIGH, True),
            (2, 22, D(2022, 1, 1), HIGH, True),          # overlap and a second current version
        ],
        "member_key long, version_key long, valid_from date, valid_to date, is_current boolean",
    )
    gaps = lib.check_no_gaps_or_overlaps(broken)
    current = lib.check_one_current_version(broken)
    assert gaps["failing"] == 2
    assert current["failing"] == 1
    assert lib.check_unique_version_key(broken)["passed"] is True


def test_sample_dimensions_pass_every_structural_check(dims, lib):
    for dimension in dims:
        results = lib.run_dimension_checks(dimension)
        assert [r["passed"] for r in results] == [True, True, True]


def test_a_version_that_returns_to_old_values_gets_its_own_key(dims):
    _, customer_dim = dims
    versions = versions_of(customer_dim, "CustomerCode", "0000100023")
    # Vienna, Vienna (VAT added), Graz, Vienna again
    assert [r["ORT01"] for r in versions] == ["Vienna", "Vienna", "Graz", "Vienna"]
    assert len({r["member_key"] for r in versions}) == 1
    assert len({r["version_key"] for r in versions}) == 4


def test_duplicates_and_repeats_in_the_sample_data(dims):
    _, customer_dim = dims
    # 0000100031 was delivered twice; 0000100024 repeats its attributes
    assert len(versions_of(customer_dim, "CustomerCode", "0000100031")) == 1
    assert len(versions_of(customer_dim, "CustomerCode", "0000100024")) == 1


def test_registered_sql_checks_agree_with_the_notebook(spark, dims):
    country_dim, customer_dim = dims
    views = {"lh_gold.dim_customer": customer_dim, "lh_gold.dim_country": country_dim}
    checks = registered_dq_checks()
    assert len(checks) == 6
    for check in checks:
        view_name = check["target_table"].replace("lh_gold.", "check_")
        views[check["target_table"]].createOrReplaceTempView(view_name)
        failing = spark.sql(check["check_sql"].replace(check["target_table"], view_name)).count()
        assert failing == 0, check["check_name"]


def test_registered_sql_checks_fail_on_a_broken_dimension(spark, dims):
    _, customer_dim = dims
    # Deliver one current version twice
    current_row = customer_dim.filter("CustomerCode = '0000100024'")
    customer_dim.unionByName(current_row).createOrReplaceTempView("check_broken")
    for check in registered_dq_checks():
        if check["target_table"] == "lh_gold.dim_customer":
            failing = spark.sql(check["check_sql"].replace(check["target_table"], "check_broken")).count()
            assert failing > 0, check["check_name"]


def test_empty_input_gives_empty_versions(spark, lib):
    empty = change_rows(spark, [])
    versions = lib.build_scd2_versions(empty, ["KUNNR"])
    assert versions.count() == 0
    assert versions.columns == ["KUNNR", "ORT01", "valid_from", "valid_to", "is_current"]


def test_empty_silver_gives_only_the_reserved_members(spark, load_notebook, dims):
    country_dim, _ = dims
    nb = load_with_library(load_notebook, "nb_dim_customer.Notebook")
    column_map = read_sample_csv(spark, "meta_column_map.csv")
    empty_a = read_sample_csv(spark, "kna1_sys_a.csv").limit(0)
    empty_b = read_sample_csv(spark, "kna1_sys_b.csv").limit(0)
    customer_dim = nb.build_customer_dimension(column_map, empty_a, empty_b, country_dim)
    rows = sorted(customer_dim.collect(), key=lambda r: r["member_key"])
    assert [(r["member_key"], r["NAME1"]) for r in rows] == [(-2, "Not assigned"), (-1, "Not available")]
    assert all(result["passed"] for result in nb.run_checks(customer_dim))
