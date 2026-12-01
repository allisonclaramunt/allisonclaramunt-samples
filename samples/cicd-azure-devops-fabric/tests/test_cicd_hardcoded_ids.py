"""The ID scanner flags hard-coded GUIDs and ignores parameterised ones and logicalIds."""

import pytest

PARAMETERISED = "00000000-0000-0000-0000-00000000a001"
PLANTED = "00000000-0000-0000-0000-0000000000ff"
NOTEBOOK_ID = "00000000-0000-0000-0000-000000000101"
PIPELINE_ID = "00000000-0000-0000-0000-000000000102"

PARAMETER_FILE = """
find_replace:
  - find_value: "%s"
    replace_value:
      DEV: "%s"
      QA: "00000000-0000-0000-0000-00000000b001"
      PROD: "00000000-0000-0000-0000-00000000c001"
""" % (PARAMETERISED, PARAMETERISED)


@pytest.fixture
def scanner(sample_module):
    return sample_module("checks/find_hardcoded_ids.py")


@pytest.fixture
def repo(tmp_path, item_writer):
    """A fake repository: one notebook, one pipeline that calls it, one parameter file."""
    items = tmp_path / "fabric"
    item_writer(items, "nb_a.Notebook", "Notebook", NOTEBOOK_ID,
                {"notebook-content.py": '# Fabric notebook source\n# META "default_lakehouse_workspace_id": "%s"\n' % PARAMETERISED})
    item_writer(items, "pl_a.DataPipeline", "DataPipeline", PIPELINE_ID,
                {"pipeline-content.json": '{"properties": {"activities": [{"notebookId": "%s"}]}}' % NOTEBOOK_ID})
    parameter_file = tmp_path / "parameter.yml"
    parameter_file.write_text(PARAMETER_FILE, encoding="utf-8")
    return items, parameter_file


def test_parameterised_ids_and_logical_ids_pass(scanner, repo):
    items, parameter_file = repo
    assert scanner.scan_items(items, parameter_file) == []


def test_planted_guid_is_flagged_with_file_and_line(scanner, repo):
    items, parameter_file = repo
    # Plant a hard-coded ID on line 2 of the pipeline
    content = items / "pl_a.DataPipeline" / "pipeline-content.json"
    content.write_text('{"properties": {"activities": [\n{"workspaceId": "%s"}]}}' % PLANTED, encoding="utf-8")

    findings = scanner.scan_items(items, parameter_file)

    assert len(findings) == 1
    path, line_number, guid = findings[0]
    assert path.name == "pipeline-content.json"
    assert line_number == 2
    assert guid == PLANTED


def test_upper_case_guid_still_matches_its_parameter(scanner, repo):
    items, parameter_file = repo
    content = items / "nb_a.Notebook" / "notebook-content.py"
    content.write_text("# Fabric notebook source\nworkspace = '%s'\n" % PARAMETERISED.upper(), encoding="utf-8")
    assert scanner.scan_items(items, parameter_file) == []


def test_main_returns_1_on_a_finding(scanner, repo):
    items, parameter_file = repo
    notebook = items / "nb_a.Notebook" / "notebook-content.py"
    notebook.write_text("# Fabric notebook source\nlakehouse = '%s'\n" % PLANTED, encoding="utf-8")
    assert scanner.main([str(items), str(parameter_file)]) == 1


def test_find_guids_reads_every_guid_of_a_line(scanner):
    text = "first line\n%s and %s\n" % (PLANTED, NOTEBOOK_ID)
    assert scanner.find_guids(text) == [(2, PLANTED), (2, NOTEBOOK_ID)]


def test_sample_items_hold_no_hard_coded_id(scanner, sample_dir):
    findings = scanner.scan_items(sample_dir / "fabric", sample_dir / "deploy" / "parameter.yml")
    assert findings == []
