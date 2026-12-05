"""Business keys from config, member and version keys, the system prefix and the template guard."""

import re

import pytest

from dims_sample_data import (
    FABRIC_DIR,
    SQL_DIR,
    load_library,
    load_with_library,
    read_sample_csv,
    sample_dimensions,
)


@pytest.fixture(scope="module")
def lib(load_notebook):
    return load_library(load_notebook)


@pytest.fixture(scope="module")
def column_map(spark):
    return read_sample_csv(spark, "meta_column_map.csv")


def test_business_key_drops_client_and_language(lib, column_map):
    # KNA1 key MANDT + KUNNR -> KUNNR; T005T key MANDT + SPRAS + LAND1 -> LAND1
    assert lib.business_key_for(column_map, "KNA1") == "KUNNR"
    assert lib.business_key_for(column_map, "T005") == "LAND1"
    assert lib.business_key_for(column_map, "T005T") == "LAND1"


def test_several_key_fields_need_a_declared_code(spark, lib):
    storage_locations = spark.createDataFrame(
        [("T001L", "MANDT", "X", 1), ("T001L", "WERKS", "X", 2), ("T001L", "LGORT", "X", 3)],
        "table_name string, column_name string, is_key string, column_order int",
    )
    # Two fields left: the notebook stops until the code is declared
    with pytest.raises(ValueError, match="declared_code"):
        lib.business_key_for(storage_locations, "T001L")
    # A declared code must be one of the key fields
    assert lib.business_key_for(storage_locations, "T001L", declared_code="LGORT") == "LGORT"
    with pytest.raises(ValueError, match="not a key field"):
        lib.business_key_for(storage_locations, "T001L", declared_code="LIFNR")


def test_attributes_come_in_column_order(lib, column_map):
    assert lib.attribute_columns_for(column_map, "KNA1") == [
        "NAME1", "ORT01", "PSTLZ", "LAND1", "SPRAS", "STCEG", "KTOKD", "LOEVM"
    ]
    assert lib.attribute_columns_for(column_map, "T005") == ["WAERS", "INTCA"]


def test_member_key_ignores_the_system_for_shared_codes(spark, lib):
    rows = spark.createDataFrame(
        [("SYS_A", "0000100023"), ("SYS_B", "0000100023"), ("SYS_A", "0000100024")],
        "source_system string, CustomerCode string",
    )
    shared = {(r["source_system"], r["CustomerCode"]): r["member_key"]
              for r in lib.add_member_key(rows, "CustomerCode", True).collect()}
    per_system = {(r["source_system"], r["CustomerCode"]): r["member_key"]
                  for r in lib.add_member_key(rows, "CustomerCode", False).collect()}
    # Shared code: one key whatever the system
    assert shared[("SYS_A", "0000100023")] == shared[("SYS_B", "0000100023")]
    assert shared[("SYS_A", "0000100023")] != shared[("SYS_A", "0000100024")]
    # Code with a meaning per system: one key per system
    assert per_system[("SYS_A", "0000100023")] != per_system[("SYS_B", "0000100023")]
    # Keys are positive, so they never clash with -1 and -2
    assert all(key > 0 for key in list(shared.values()) + list(per_system.values()))


def test_member_key_is_stable_across_runs(spark, lib):
    rows = spark.createDataFrame([("SYS_A", "AT")], "source_system string, CountryCode string")
    first = lib.add_member_key(rows, "CountryCode", True).collect()[0]["member_key"]
    second = lib.add_member_key(rows, "CountryCode", True).collect()[0]["member_key"]
    assert first == second


def test_system_prefix_keeps_both_systems_apart(spark, lib):
    plants_a = spark.createDataFrame([("1000", "Plant north")], "WERKS string, NAME1 string")
    plants_b = spark.createDataFrame([("1000", "Plant south")], "WERKS string, NAME1 string")
    stacked = lib.stack_systems_with_prefix(plants_a, plants_b, "WERKS")
    codes = {row["WERKS"]: row["NAME1"] for row in stacked.collect()}
    assert codes == {"A-1000": "Plant north", "B-1000": "Plant south"}


def test_customer_codes_keep_leading_zeros(spark, load_notebook):
    _, customer_dim = sample_dimensions(spark, load_notebook)
    codes = {row["CustomerCode"] for row in customer_dim.filter("member_key > 0").collect()}
    assert codes == {"0000100023", "0000100024", "0000100025", "0000100026", "0000100027", "0000100031"}


def test_column_map_csv_matches_sql_seed(spark, column_map):
    seed_text = (SQL_DIR / "01_meta_column_map.sql").read_text(encoding="utf-8")
    pattern = r"\(N'(\w+)', N'(\w+)', N'([^']+)', '(X?)', (\d+)\)"
    seed_rows = {(t, c, d, k, int(o)) for t, c, d, k, o in re.findall(pattern, seed_text)}
    csv_rows = {
        (r["table_name"], r["column_name"], r["data_type"], r["is_key"], r["column_order"])
        for r in column_map.collect()
    }
    assert len(seed_rows) == 18
    assert csv_rows == seed_rows


def test_template_guard_stops_a_copy_with_placeholders(load_notebook):
    with pytest.raises(ValueError, match="grain_table"):
        load_with_library(load_notebook, "nb_template_dimension.Notebook")


def test_filled_copies_pass_the_guard(load_notebook):
    customer = load_with_library(load_notebook, "nb_dim_customer.Notebook")
    country = load_with_library(load_notebook, "nb_dim_country.Notebook")
    assert customer.code_column == "CustomerCode"
    assert country.code_column == "CountryCode"
    assert (FABRIC_DIR / "nb_template_dimension.Notebook" / ".platform").exists()
