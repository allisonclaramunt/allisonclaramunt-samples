"""Two SAP systems harmonised field by field: SYS_A wins, SYS_B fills empty fields, version by version."""

import datetime

import pytest

from dims_sample_data import load_library, read_sample_csv, sample_dimensions, versions_of

D = datetime.date
HIGH = D(9999, 12, 31)


@pytest.fixture(scope="module")
def lib(load_notebook):
    return load_library(load_notebook)


@pytest.fixture(scope="module")
def dims(spark, load_notebook):
    return sample_dimensions(spark, load_notebook)


def current(df, code_column, code):
    return [r for r in versions_of(df, code_column, code) if r["is_current"]][0]


def test_sys_a_wins_when_it_has_a_value(dims):
    country_dim, customer_dim = dims
    # RO: RON in SYS_A, ROL in SYS_B
    assert current(country_dim, "CountryCode", "RO")["WAERS"] == "RON"
    # 0000100023: the SYS_B name "Contoso Retail GmbH" never replaces the SYS_A name
    assert {r["NAME1"] for r in versions_of(customer_dim, "CustomerCode", "0000100023")} == {"Contoso Retail"}


def test_sys_b_fills_blank_and_null_fields(dims):
    country_dim, customer_dim = dims
    # FR: blank currency in SYS_A, EUR in SYS_B
    france = current(country_dim, "CountryCode", "FR")
    assert (france["WAERS"], france["source_system"]) == ("EUR", "SYS_A")
    # 0000100027: blank name and NULL city in SYS_A
    customer = current(customer_dim, "CustomerCode", "0000100027")
    assert customer["NAME1"] == "Northwind Supply"
    assert customer["ORT01"] == "Lyon"
    assert customer["PSTLZ"] == "69001"
    assert customer["source_system"] == "SYS_A"


def test_a_code_in_one_system_keeps_that_row(dims):
    country_dim, customer_dim = dims
    # CH and 0000100031 exist in SYS_B only
    switzerland = current(country_dim, "CountryCode", "CH")
    assert (switzerland["WAERS"], switzerland["source_system"]) == ("CHF", "SYS_B")
    assert current(customer_dim, "CustomerCode", "0000100031")["source_system"] == "SYS_B"
    # 0000100025 exists in SYS_A only: nothing to fill, NULL and blank stay as sent
    northwind = current(customer_dim, "CustomerCode", "0000100025")
    assert northwind["ORT01"] is None
    assert northwind["PSTLZ"] == ""


def test_sys_b_fills_only_from_the_day_it_has_the_value(dims):
    _, customer_dim = dims
    versions = versions_of(customer_dim, "CustomerCode", "0000100023")
    # The VAT number is blank in SYS_A; SYS_B has it from 2021-06-01
    assert [(r["valid_from"], r["valid_to"], r["STCEG"]) for r in versions] == [
        (D(2021, 1, 1), D(2021, 5, 31), ""),
        (D(2021, 6, 1), D(2023, 4, 30), "ATU00000001"),
        (D(2023, 5, 1), D(2024, 8, 31), "ATU00000001"),
        (D(2024, 9, 1), HIGH, "ATU00000001"),
    ]


def test_fields_filled_from_sys_b_are_counted(spark, lib):
    fields = ["NAME1", "ORT01", "PSTLZ", "LAND1", "SPRAS", "STCEG", "KTOKD", "LOEVM"]
    versions = []
    for file_name in ["kna1_sys_a.csv", "kna1_sys_b.csv"]:
        rows = read_sample_csv(spark, file_name).select("KUNNR", *fields, "valid_from")
        versions.append(lib.build_scd2_versions(rows, ["KUNNR"]))
    aligned = lib.align_systems(versions[0], versions[1], ["KUNNR"])
    counts = lib.count_fields_from_sys_b(aligned, fields)
    # NAME1 and ORT01 for 0000100027; STCEG for 0000100027 and three slices of 0000100023
    assert counts == {"NAME1": 1, "ORT01": 1, "PSTLZ": 0, "LAND1": 0, "SPRAS": 0, "STCEG": 4, "KTOKD": 0, "LOEVM": 0}


def test_keys_and_technical_fields_are_never_filled(dims):
    _, customer_dim = dims
    # The client differs per system and is dropped; the code is never taken from the other system
    assert "MANDT" not in customer_dim.columns
    assert "KUNNR" not in customer_dim.columns
    assert customer_dim.columns[:3] == ["member_key", "version_key", "CustomerCode"]


def test_harmonising_with_an_empty_system(spark, lib):
    sys_a = lib.build_scd2_versions(
        spark.createDataFrame([("AT", "EUR", D(2020, 1, 1))], "LAND1 string, WAERS string, valid_from date"),
        ["LAND1"],
    )
    sys_b = sys_a.limit(0)
    rows = lib.harmonise_systems(sys_a, sys_b, ["LAND1"], ["WAERS"]).collect()
    assert [(r["LAND1"], r["WAERS"], r["source_system"], r["is_current"]) for r in rows] == [
        ("AT", "EUR", "SYS_A", True)
    ]
