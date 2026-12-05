"""Naming rules accept and reject the right names; definitions parse."""

import pytest


@pytest.fixture
def names(sample_module):
    return sample_module("checks/check_item_names.py")


@pytest.fixture
def definitions(sample_module):
    return sample_module("checks/check_item_definitions.py")


@pytest.mark.parametrize("name, item_type", [
    ("nb_hello_gold", "Notebook"),
    ("nb_ingest_file_v2", "Notebook"),
    ("pl_daily_load", "DataPipeline"),
    ("sm_sales", "SemanticModel"),
])
def test_valid_names_pass(names, name, item_type):
    assert names.is_valid_item_name(name, item_type)


@pytest.mark.parametrize("name, item_type", [
    ("NB_Hello_Gold", "Notebook"),     # upper case
    ("nb-hello-gold", "Notebook"),     # hyphens
    ("nb_hello__gold", "Notebook"),    # double underscore
    ("nb_hello_", "Notebook"),         # trailing underscore
    ("nb_", "Notebook"),               # prefix only
    ("hello_gold", "Notebook"),        # no prefix
    ("pl_daily_load", "Notebook"),     # prefix of another type
    ("nb_daily_load", "DataPipeline"),
    ("sm_Sales", "SemanticModel"),
    ("lh_gold", "Lakehouse"),          # type outside the rules
])
def test_invalid_names_fail(names, name, item_type):
    assert not names.is_valid_item_name(name, item_type)


def test_wrong_prefix_message_names_the_expected_prefix(names):
    assert names.name_problems("pl_daily_load", "Notebook") == [
        "'pl_daily_load' must start with 'nb_' (type Notebook)"
    ]


def test_display_name_must_equal_folder_name(names, tmp_path, item_writer):
    folder = item_writer(tmp_path, "nb_a.Notebook", "Notebook", "00000000-0000-0000-0000-000000000101", {})
    (folder / ".platform").write_text(
        '{"metadata": {"type": "Notebook", "displayName": "nb_b"}, "config": {"logicalId": "x"}}', encoding="utf-8")
    assert names.folder_problems(folder) == ["folder 'nb_a.Notebook' holds displayName 'nb_b'"]


def test_sample_items_follow_the_rules(names, sample_dir):
    assert names.main([str(sample_dir / "fabric")]) == 0


def test_broken_pipeline_json_is_reported(definitions, tmp_path, item_writer):
    item_writer(tmp_path, "pl_a.DataPipeline", "DataPipeline", "00000000-0000-0000-0000-000000000102",
                {"pipeline-content.json": '{"properties": {"activities": [ }'})
    problems = definitions.definition_problems(tmp_path)
    assert len(problems) == 1
    assert "is not valid JSON" in problems[0]


def test_notebook_without_fabric_header_is_reported(definitions, tmp_path, item_writer):
    item_writer(tmp_path, "nb_a.Notebook", "Notebook", "00000000-0000-0000-0000-000000000101",
                {"notebook-content.py": "print('hello')\n"})
    problems = definitions.definition_problems(tmp_path)
    assert problems == ["%s does not start with '# Fabric notebook source'"
                        % (tmp_path / "nb_a.Notebook" / "notebook-content.py").as_posix()]


def test_shared_logical_id_is_reported(definitions, tmp_path, item_writer):
    same_id = "00000000-0000-0000-0000-000000000101"
    item_writer(tmp_path, "nb_a.Notebook", "Notebook", same_id, {"notebook-content.py": "# Fabric notebook source\n"})
    item_writer(tmp_path, "nb_b.Notebook", "Notebook", same_id, {"notebook-content.py": "# Fabric notebook source\n"})
    assert definitions.definition_problems(tmp_path) == [
        "logicalId %s is used by nb_a.Notebook and nb_b.Notebook" % same_id
    ]


def test_sample_item_definitions_parse(definitions, sample_dir):
    assert definitions.definition_problems(sample_dir / "fabric") == []
