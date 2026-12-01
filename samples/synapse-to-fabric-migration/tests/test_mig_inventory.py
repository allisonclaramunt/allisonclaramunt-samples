"""inventory.py: every object of the export is listed, with the right complexity, reason, target and wave."""

import csv

import pytest

from mig_paths import CURRENT, SAMPLE  # also puts migration/ on sys.path

import inventory  # noqa: E402

EXPECTED = {
    # object: (type, complexity, wave)
    "<workspaceName>": ("workspace", "Low", 1),
    "sqldw_sales": ("dedicated SQL pool", "Medium", 1),
    "sp_medium": ("Spark pool", "Low", 1),
    "ls_azure_sql_erp": ("linked service (AzureSqlDatabase)", "Low", 1),
    "ls_adls_lake": ("linked service (AzureBlobFS)", "Low", 1),
    "eds_raw": ("SQL external data source", "High", 1),
    "eff_parquet": ("SQL external file format", "High", 1),
    "ext.kna1": ("SQL external table", "High", 1),
    "stg.sales_items": ("SQL table", "Medium", 1),
    "dbo.dim_customer": ("SQL table", "Medium", 1),
    "dbo.fact_sales": ("SQL table", "Medium", 1),
    "dbo.load_log": ("SQL table", "Medium", 1),
    "ds_erp_sql_table": ("dataset", "Low", 2),
    "ds_raw_parquet": ("dataset", "Low", 2),
    "pl_copy_erp_to_raw": ("pipeline", "Low", 2),
    "pl_transform_tables": ("pipeline", "Medium", 2),
    "nb_clean_erp_table": ("notebook", "Low", 2),
    "nb_build_sales_items": ("notebook", "High", 2),
    "pl_daily_sales": ("pipeline", "Medium", 3),
    "dbo.mv_customer_sales": ("SQL materialized view", "High", 3),
    "dbo.usp_load_fact_sales": ("SQL procedure", "High", 3),
}


@pytest.fixture(scope="module")
def rows(mapping):
    return inventory.build_inventory(CURRENT, mapping)


@pytest.fixture(scope="module")
def by_object(rows):
    return {r["object"]: r for r in rows}


def test_every_object_is_listed_once(rows):
    names = [r["object"] for r in rows]
    assert sorted(names) == sorted(EXPECTED)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_type_complexity_and_wave(by_object, name):
    kind, complexity, wave = EXPECTED[name]
    row = by_object[name]
    assert (row["type"], row["complexity"], row["wave"]) == (kind, complexity, wave)


def test_reasons_name_what_drives_the_complexity(by_object):
    assert "materialized_view" in by_object["dbo.mv_customer_sales"]["reason"]
    assert "identity" in by_object["dbo.dim_customer"]["reason"]
    assert "synapsesql" in by_object["nb_build_sales_items"]["reason"]
    assert "session sizing" in by_object["pl_transform_tables"]["reason"]
    assert by_object["pl_copy_erp_to_raw"]["reason"] == "converts automatically: Copy"
    # A note that repeats in several cells is listed once
    assert by_object["nb_clean_erp_table"]["reason"].count("mssparkutils -> notebookutils") == 1


def test_targets_come_from_the_mapping(by_object):
    assert by_object["dbo.mv_customer_sales"]["target_item"] == "wh_sales.dbo.v_customer_sales (plain view)"
    assert by_object["ls_adls_lake"]["target_item"].endswith("OneLake shortcut lh_bronze/Files/raw")
    assert by_object["nb_build_sales_items"]["target_item"] == "nb_build_sales_items.Notebook"
    assert by_object["ds_raw_parquet"]["target_item"] == "inlined in pl_copy_erp_to_raw"


def test_rows_are_ordered_by_wave(rows):
    waves = [r["wave"] for r in rows]
    assert waves == sorted(waves)


def test_create_schema_is_not_an_object():
    assert inventory.sql_object("CREATE SCHEMA stg;") is None
    assert inventory.sql_object("-- CREATE TABLE x\nCREATE VIEW dbo.v AS SELECT 1 AS a;") == ("view", "dbo.v")


def test_arm_names_resolve_parameters_and_variables():
    variables = {"sqlPoolName": "sqldw_sales"}
    assert inventory.arm_object_name("[concat(parameters('workspaceName'), '/ls_adls_lake')]", variables) == "ls_adls_lake"
    assert inventory.arm_object_name("[concat(parameters('workspaceName'), '/', variables('sqlPoolName'))]", variables) == "sqldw_sales"
    assert inventory.arm_object_name("[parameters('workspaceName')]", variables) == "<workspaceName>"


def test_committed_inventory_csv_is_up_to_date(rows):
    with open(str(SAMPLE / "migration" / "inventory.csv"), newline="", encoding="utf-8") as handle:
        committed = list(csv.DictReader(handle))
    assert committed == [{k: str(v) for k, v in r.items()} for r in rows], "run: python migration/inventory.py"
