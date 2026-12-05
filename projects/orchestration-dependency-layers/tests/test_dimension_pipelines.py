"""Pipeline definitions: sequential layers, parallel bounded dimensions, retries, stop before the fact build."""

import json

import pytest

from orchestration_sample_data import FABRIC


def read_pipeline(name):
    """The parsed pipeline-content.json of one pipeline item."""
    path = FABRIC / (name + ".DataPipeline") / "pipeline-content.json"
    return json.loads(path.read_text(encoding="utf-8"))["properties"]


def activity(activities, name):
    """The activity with this name from a list of activities."""
    for item in activities:
        if item["name"] == name:
            return item
    raise KeyError(name)


@pytest.fixture(scope="module")
def parent():
    return read_pipeline("pl_load_dimensions")


@pytest.fixture(scope="module")
def child():
    return read_pipeline("pl_load_dimension_layer")


def test_layers_run_one_after_another(parent):
    for_each = activity(parent["activities"], "for_each_layer")
    assert for_each["typeProperties"]["isSequential"] is True
    assert "firstRow.layers" in for_each["typeProperties"]["items"]["value"]


def test_each_layer_runs_the_child_pipeline_and_waits(parent):
    for_each = activity(parent["activities"], "for_each_layer")
    gate = activity(for_each["typeProperties"]["activities"], "if_earlier_layers_succeeded")
    run_layer = activity(gate["typeProperties"]["ifTrueActivities"], "run_layer")
    # Fabric invokes a child pipeline with InvokePipeline (the ADF ExecutePipeline type does not import)
    assert run_layer["type"] == "InvokePipeline"
    assert run_layer["typeProperties"]["operationType"] == "InvokeFabricPipeline"
    assert run_layer["typeProperties"]["pipelineId"] == "00000000-0000-0000-0000-000000004003"
    assert run_layer["typeProperties"]["waitOnCompletion"] is True


def test_a_failed_layer_skips_later_layers(parent):
    for_each = activity(parent["activities"], "for_each_layer")
    gate = activity(for_each["typeProperties"]["activities"], "if_earlier_layers_succeeded")
    assert gate["typeProperties"]["expression"]["value"] == "@not(variables('layer_failed'))"
    mark = activity(gate["typeProperties"]["ifTrueActivities"], "mark_layer_failed")
    assert mark["dependsOn"][0] == {"activity": "run_layer", "dependencyConditions": ["Failed"]}


def test_fact_build_waits_for_the_failure_gate(parent):
    gate = activity(parent["activities"], "if_a_layer_failed")
    assert gate["typeProperties"]["ifTrueActivities"][0]["type"] == "Fail"
    fact = activity(parent["activities"], "build_fact")
    assert fact["dependsOn"] == [{"activity": "if_a_layer_failed", "dependencyConditions": ["Succeeded"]}]


def test_dimensions_of_a_layer_run_in_parallel_with_a_bound(child):
    for_each = activity(child["activities"], "for_each_dimension")
    assert for_each["typeProperties"]["isSequential"] is False
    assert 1 < for_each["typeProperties"]["batchCount"] <= 8


def test_dimension_notebook_retries(child):
    for_each = activity(child["activities"], "for_each_dimension")
    notebook = activity(for_each["typeProperties"]["activities"], "run_dimension_notebook")
    assert notebook["type"] == "TridentNotebook"
    assert notebook["policy"]["retry"] >= 1
    assert notebook["typeProperties"]["notebookId"]["value"] == "@item().notebook_id"
