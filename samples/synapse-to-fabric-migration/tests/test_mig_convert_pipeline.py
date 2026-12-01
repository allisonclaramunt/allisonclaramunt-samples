"""convert_pipeline.py: activity mapping, inlined datasets, the manual review list, and items that pass the format checks."""

import copy
import json

import pytest

from mig_paths import CURRENT, SAMPLE, TARGET  # also puts migration/ on sys.path

import convert_pipeline as cp  # noqa: E402
from fabric_items import check_item, find_items, logical_ids_by_type

ZERO_WORKSPACE = "00000000-0000-0000-0000-000000000000"


@pytest.fixture(scope="module")
def datasets():
    return cp.load_json_folder(CURRENT / "datasets")


@pytest.fixture(scope="module")
def synapse():
    return cp.load_json_folder(CURRENT / "pipelines")


@pytest.fixture(scope="module")
def converted(synapse, datasets, mapping):
    return {name: cp.convert_pipeline(p, datasets, mapping) for name, p in synapse.items()}


def activities_by_name(content):
    """Every activity of a converted pipeline, nested ones included, by name."""
    result = {}

    def walk(activities):
        for activity in activities:
            result[activity["name"]] = activity
            for key in cp.NESTED_KEYS:
                walk(activity.get("typeProperties", {}).get(key, []))

    walk(content["properties"]["activities"])
    return result


def test_synapse_notebook_becomes_trident_notebook(converted, mapping):
    activity = activities_by_name(converted["pl_transform_tables"]["content"])["Clean table"]
    assert activity["type"] == "TridentNotebook"
    assert activity["typeProperties"]["notebookId"] == mapping["items"]["nb_clean_erp_table"]["logicalId"]
    assert activity["typeProperties"]["workspaceId"] == ZERO_WORKSPACE
    assert activity["typeProperties"]["parameters"]["table_name"]["value"]["value"] == "@item()"
    # The Spark pool and the session sizing are gone from the Fabric activity
    for key in cp.SPARK_SESSION_KEYS:
        assert key not in activity["typeProperties"]


def test_session_sizing_goes_to_manual_review(converted):
    lines = converted["pl_transform_tables"]["manual_review"]
    assert len(lines) == 1
    assert lines[0]["activity"] == "Clean table" and "session sizing" in lines[0]["finding"]
    # "Build sales items" names only the pool: dropped without a review line
    assert all(line["activity"] != "Build sales items" for line in lines)


def test_execute_pipeline_becomes_invoke_pipeline(converted, mapping):
    acts = activities_by_name(converted["pl_daily_sales"]["content"])
    for name, child in (("Copy ERP table", "pl_copy_erp_to_raw"), ("Transform tables", "pl_transform_tables")):
        activity = acts[name]
        props = activity["typeProperties"]
        assert activity["type"] == "InvokePipeline"
        assert props["operationType"] == "InvokeFabricPipeline"
        assert props["pipelineId"] == mapping["items"][child]["logicalId"]
        assert props["workspaceId"] == ZERO_WORKSPACE
        assert props["waitOnCompletion"] is True
        assert activity["externalReferences"]["connection"] == mapping["pipeline_invoke_connection"]


def test_sql_pool_procedure_runs_on_the_warehouse(converted, mapping):
    activity = activities_by_name(converted["pl_daily_sales"]["content"])["Load fact sales"]
    assert activity["type"] == "SqlServerStoredProcedure"
    assert "sqlPool" not in activity
    service = activity["linkedService"]["properties"]
    assert service["type"] == "DataWarehouse"
    assert service["typeProperties"]["artifactId"] == mapping["sql_pools"]["sqldw_sales"]["artifactId"]
    assert activity["typeProperties"]["storedProcedureName"] == "[dbo].[usp_load_fact_sales]"
    assert [line["activity"] for line in converted["pl_daily_sales"]["manual_review"]] == ["Load fact sales"]


def test_copy_inlines_datasets_and_uses_connection_placeholders(converted, mapping):
    activity = activities_by_name(converted["pl_copy_erp_to_raw"]["content"])["Copy table to raw"]
    assert "inputs" not in activity and "outputs" not in activity
    source = activity["typeProperties"]["source"]["datasetSettings"]
    sink = activity["typeProperties"]["sink"]["datasetSettings"]
    assert source["externalReferences"]["connection"] == mapping["linked_services"]["ls_azure_sql_erp"]
    assert sink["externalReferences"]["connection"] == mapping["linked_services"]["ls_adls_lake"]
    # @dataset().x became the value the activity passed
    assert source["typeProperties"]["table"]["value"] == "@pipeline().parameters.table_name"
    assert sink["typeProperties"]["location"]["folderPath"]["value"].startswith("@concat('erp/'")
    assert "dataset()" not in json.dumps(activity)
    assert converted["pl_copy_erp_to_raw"]["manual_review"] == []


def test_unknown_activity_becomes_a_fail_placeholder(datasets, mapping):
    synapse = {"name": "pl_with_data_flow", "properties": {"activities": [
        {"name": "Dedupe customers", "type": "ExecuteDataFlow", "dependsOn": [],
         "typeProperties": {"dataflow": {"referenceName": "df_dedupe", "type": "DataFlowReference"}}},
        {"name": "After", "type": "Wait", "dependsOn": [{"activity": "Dedupe customers", "dependencyConditions": ["Succeeded"]}],
         "typeProperties": {"waitTimeInSeconds": 1}},
    ]}}
    result = cp.convert_pipeline(synapse, datasets, mapping)
    acts = activities_by_name(result["content"])
    assert acts["Dedupe customers"]["type"] == "Fail"
    assert acts["Dedupe customers"]["typeProperties"]["errorCode"] == "MIGRATION_MANUAL_REVIEW"
    assert acts["After"]["dependsOn"][0]["activity"] == "Dedupe customers"  # the graph stays intact
    findings = [(line["activity"], line["effort"]) for line in result["manual_review"]]
    assert ("Dedupe customers", "High") in findings
    assert ("-", "Medium") in findings  # the pipeline itself has no logicalId in the mapping


def test_unmapped_child_pipeline_and_unresolved_dataset_are_flagged(synapse, datasets, mapping):
    trimmed = copy.deepcopy(mapping)
    del trimmed["items"]["pl_copy_erp_to_raw"]
    del trimmed["linked_services"]["ls_adls_lake"]
    parent = cp.convert_pipeline(synapse["pl_daily_sales"], datasets, trimmed)
    assert activities_by_name(parent["content"])["Copy ERP table"]["type"] == "Fail"
    child = cp.convert_pipeline(synapse["pl_copy_erp_to_raw"], datasets, trimmed)
    assert activities_by_name(child["content"])["Copy table to raw"]["type"] == "Fail"
    assert any("ls_adls_lake" in line["finding"] for line in child["manual_review"])


def test_dataset_parameters_that_are_not_plain_are_unresolved():
    value = {"value": "@concat('x/', dataset().folder)", "type": "Expression"}
    new_value, missing = cp.substitute_dataset_parameters(value, {"folder": "a"})
    assert new_value == value and missing == ["@concat('x/', dataset().folder)"]


def test_committed_target_is_the_converter_output(tmp_path, mapping):
    """target/fabric holds exactly what the converter writes; regenerate with: python migration/convert_pipeline.py"""
    cp.convert_all(CURRENT / "pipelines", CURRENT / "datasets", mapping, tmp_path)
    for generated in sorted(tmp_path.rglob("*")):
        if generated.is_file():
            committed = TARGET / "fabric" / generated.relative_to(tmp_path)
            assert committed.read_text(encoding="utf-8") == generated.read_text(encoding="utf-8"), committed


def test_converted_pipelines_pass_the_fabric_item_checks(tmp_path, mapping, datasets):
    """Committed target items, the Graph items, and a pipeline with a Fail placeholder all pass check_item."""
    extra = {"name": "pl_with_placeholder", "properties": {"activities": [
        {"name": "Run spark job", "type": "SparkJob", "dependsOn": [], "typeProperties": {}}]}}
    result = cp.convert_pipeline(extra, datasets, mapping)
    cp.write_item(result, {"items": {"pl_with_placeholder": {"type": "DataPipeline",
                                                            "logicalId": "00000000-0000-0000-0000-000000004099"}}}, tmp_path)
    items = find_items(SAMPLE) + find_items(tmp_path)
    index = logical_ids_by_type(items)
    names = sorted(item.name for item in items)
    assert "pl_daily_sales.DataPipeline" in names and "pl_with_placeholder.DataPipeline" in names
    for item in items:
        assert check_item(item, index) == [], item.name
