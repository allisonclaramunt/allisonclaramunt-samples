"""One owner per source table: the notebook check and the SQL check query agree."""

import pytest
from pyspark.sql import functions as F

from orchestration_sample_data import PLAN_NOTEBOOK, SQL, read_sap_csv

START_MARKER = "-- check:double_owner:start"
END_MARKER = "-- check:double_owner:end"


@pytest.fixture(scope="module")
def nb(load_notebook):
    return load_notebook(PLAN_NOTEBOOK)


@pytest.fixture(scope="module")
def owner_df(spark):
    return read_sap_csv(spark, "source_table_owner.csv")


def read_check_query():
    """The double-owner check query from the SQL script, between its markers."""
    text = (SQL / "02_meta_source_owner.sql").read_text(encoding="utf-8")
    start = text.index(START_MARKER) + len(START_MARKER)
    end = text.index(END_MARKER)
    return text[start:end]


def without_legacy_kna1(owner_df):
    """The owner rows after the old master-data mapping of SYS_A.KNA1 is switched off."""
    is_legacy_kna1 = (F.col("owner_pipeline") == "pl_load_legacy_masterdata") & (F.col("source_table") == "KNA1")
    return owner_df.filter(~is_legacy_kna1)


def test_double_owned_tables_are_found(nb, owner_df):
    rows = nb.find_double_owned_tables(owner_df).collect()
    found = []
    for row in rows:
        found.append((row["source_system"], row["source_table"], row["owner_count"], list(row["owner_pipelines"])))
    assert found == [
        ("SYS_A", "BKPF", 2, ["pl_load_product_finance", "pl_load_product_sales"]),
        ("SYS_A", "KNA1", 2, ["pl_load_dimensions", "pl_load_legacy_masterdata"]),
    ]


def test_switched_off_mapping_is_not_a_double(nb, owner_df):
    # SYS_A.LFA1 has an old mapping with is_active '' and one active owner
    tables = []
    for row in nb.find_double_owned_tables(owner_df).collect():
        tables.append(row["source_table"])
    assert "LFA1" not in tables


def test_same_table_in_two_systems_is_not_a_double(nb, owner_df):
    # SYS_B.KNA1 is a different source table from SYS_A.KNA1
    doubles = nb.find_double_owned_tables(owner_df).filter(F.col("source_system") == "SYS_B")
    assert doubles.count() == 0


def test_only_the_doubles_of_one_pipeline_block_it(nb, owner_df):
    rows = nb.double_owned_tables_of(owner_df, "pl_load_dimensions").collect()
    assert [(row["source_system"], row["source_table"]) for row in rows] == [("SYS_A", "KNA1")]


def test_check_names_the_table_and_both_owners(nb, owner_df):
    with pytest.raises(nb.DoubleOwnerError) as error:
        nb.check_single_owner(owner_df, "pl_load_dimensions")
    assert "SYS_A.KNA1 is owned by pl_load_dimensions, pl_load_legacy_masterdata" in str(error.value)


def test_check_passes_once_the_legacy_mapping_is_off(nb, owner_df):
    # Returns quietly; the BKPF double belongs to other pipelines
    assert nb.check_single_owner(without_legacy_kna1(owner_df), "pl_load_dimensions") is None


def test_plan_stops_on_a_double_owner(spark, nb, owner_df):
    valid_df = read_sap_csv(spark, "dimension_dependency_valid.csv")
    with pytest.raises(nb.DoubleOwnerError):
        nb.build_plan_json(valid_df, owner_df, "pl_load_dimensions")
    plan_json = nb.build_plan_json(valid_df, without_legacy_kna1(owner_df), "pl_load_dimensions")
    assert plan_json.startswith('{"layers": [{"items": [')


def test_sql_check_query_finds_the_same_tables(spark, owner_df):
    # Run the query shipped in the SQL script on the same rows
    owner_df.createOrReplaceTempView("source_table_owner")
    query = read_check_query().replace("meta.source_table_owner", "source_table_owner")
    rows = spark.sql(query).collect()
    found = []
    for row in rows:
        found.append((row["source_system"], row["source_table"], row["owner_count"]))
    assert found == [("SYS_A", "BKPF", 2), ("SYS_A", "KNA1", 2)]
