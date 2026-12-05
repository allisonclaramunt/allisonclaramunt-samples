"""Layering of the dimension dependencies: correct order, deterministic output, clear errors."""

import json

import pytest

from orchestration_sample_data import PLAN_NOTEBOOK, read_sap_csv

EXPECTED_LAYERS = [
    ["dim_country", "dim_currency", "dim_material_group", "dim_unit_of_measure"],
    ["dim_company_code", "dim_material", "dim_plant", "dim_region"],
    ["dim_customer", "dim_supplier", "dim_work_center"],
    ["dim_production_order"],
]


@pytest.fixture(scope="module")
def nb(load_notebook):
    return load_notebook(PLAN_NOTEBOOK)


@pytest.fixture(scope="module")
def valid_df(spark):
    return read_sap_csv(spark, "dimension_dependency_valid.csv")


def test_layers_follow_the_dependencies(nb, valid_df):
    # The seed config gives four layers, each sorted by name
    assert nb.plan_layers(valid_df) == EXPECTED_LAYERS


def test_every_dependency_sits_in_an_earlier_layer(nb, valid_df):
    # Rebuild the map and check the layer rule for every single dependency
    dependency_map = nb.build_dependency_map(nb.keep_active_rows(valid_df).collect())
    layer_of = {}
    for position, layer in enumerate(nb.plan_layers(valid_df)):
        for dimension in layer:
            layer_of[dimension] = position
    for dimension, dependencies in dependency_map.items():
        for dependency in dependencies:
            assert layer_of[dependency] < layer_of[dimension]


def test_switched_off_dimension_is_left_out(nb, valid_df):
    all_planned = []
    for layer in nb.plan_layers(valid_df):
        all_planned.extend(layer)
    assert "dim_customer_group_legacy" not in all_planned
    assert len(all_planned) == 12


def test_row_order_does_not_change_the_plan(spark, nb, valid_df):
    # Same rows in reverse order, plus one dependency row given twice
    reversed_rows = list(reversed(valid_df.collect()))
    reversed_rows.append(reversed_rows[0])
    shuffled_df = spark.createDataFrame(reversed_rows, valid_df.schema)
    assert nb.plan_layers(shuffled_df) == EXPECTED_LAYERS


def test_plan_json_is_the_same_text_on_every_run(nb, valid_df):
    layers = nb.plan_layers(valid_df)
    notebook_map = nb.build_notebook_map(nb.keep_active_rows(valid_df).collect())
    first = nb.plan_to_json(nb.layers_to_plan(layers, notebook_map))
    second = nb.plan_to_json(nb.layers_to_plan(nb.plan_layers(valid_df), notebook_map))
    assert first == second


def test_plan_json_shape_for_the_pipeline(nb, valid_df):
    layers = nb.plan_layers(valid_df)
    notebook_map = nb.build_notebook_map(nb.keep_active_rows(valid_df).collect())
    plan = json.loads(nb.plan_to_json(nb.layers_to_plan(layers, notebook_map)))
    # Layers are numbered from 1, in order
    assert [layer["layer"] for layer in plan["layers"]] == [1, 2, 3, 4]
    # Each item carries what the layer pipeline needs to run one notebook
    last_item = plan["layers"][3]["items"][0]
    assert last_item == {
        "dimension_name": "dim_production_order",
        "notebook_id": "00000000-0000-0000-0000-000000004112",
        "notebook_name": "nb_build_dim_production_order",
    }


def test_empty_config_gives_an_empty_plan(spark, nb, valid_df):
    empty_df = spark.createDataFrame([], valid_df.schema)
    assert nb.plan_layers(empty_df) == []
    assert nb.plan_to_json(nb.layers_to_plan([], {})) == '{"layers": []}'


def test_cycle_is_reported_with_its_path(spark, nb):
    cycle_df = read_sap_csv(spark, "dimension_dependency_cycle.csv")
    with pytest.raises(nb.DependencyCycleError) as error:
        nb.plan_layers(cycle_df)
    assert "dim_customer -> dim_region -> dim_customer" in str(error.value)


def test_self_dependency_is_a_cycle(nb):
    assert nb.find_cycle({"dim_a": {"dim_a"}}) == ["dim_a", "dim_a"]


def test_no_cycle_in_the_valid_config(nb, valid_df):
    dependency_map = nb.build_dependency_map(nb.keep_active_rows(valid_df).collect())
    assert nb.find_cycle(dependency_map) == []


def test_build_layers_alone_refuses_a_cycle(nb):
    with pytest.raises(nb.DependencyCycleError) as error:
        nb.build_layers({"dim_a": set(), "dim_b": {"dim_c"}, "dim_c": {"dim_b"}})
    assert "dim_b, dim_c" in str(error.value)


def test_missing_and_switched_off_dependencies_are_reported(spark, nb):
    missing_df = read_sap_csv(spark, "dimension_dependency_missing.csv")
    with pytest.raises(nb.MissingDependencyError) as error:
        nb.plan_layers(missing_df)
    message = str(error.value)
    # An unknown dimension and a switched-off one are both named
    assert "dim_customer depends on dim_customer_group_legacy" in message
    assert "dim_material depends on dim_material_type" in message


def test_find_missing_dependencies_lists_pairs(nb):
    dependency_map = {"dim_material": {"dim_material_type", "dim_material_group"}, "dim_material_group": set()}
    assert nb.find_missing_dependencies(dependency_map) == [("dim_material", "dim_material_type")]
