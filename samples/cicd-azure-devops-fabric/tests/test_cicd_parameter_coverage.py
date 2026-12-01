"""Every find_replace entry has DEV, QA and PROD; the reader reads the parameter file right."""

import pytest

COMPLETE = """
# comment line
find_replace:
  # Data workspace
  - find_value: "00000000-0000-0000-0000-00000000a001"
    replace_value:
      DEV: "00000000-0000-0000-0000-00000000a001"
      QA: "00000000-0000-0000-0000-00000000b001"
      PROD: "00000000-0000-0000-0000-00000000c001"

  - find_value: "gold-dev.sql.example.com"
    replace_value:
      DEV: "gold-dev.sql.example.com"
      QA: "gold-qa.sql.example.com"
      PROD: "gold-prod.sql.example.com"
    item_type: "DataPipeline"
"""

PROD_MISSING = """
find_replace:
  - find_value: "00000000-0000-0000-0000-00000000a002"
    replace_value:
      DEV: "00000000-0000-0000-0000-00000000a002"
      QA: "00000000-0000-0000-0000-00000000b002"
"""


@pytest.fixture
def coverage(sample_module):
    return sample_module("checks/check_parameter_coverage.py")


@pytest.fixture
def repo_helpers(sample_module):
    return sample_module("checks/fabric_repo.py")


def test_reader_reads_entries_values_and_fields(repo_helpers):
    entries = repo_helpers.read_find_replace_entries(COMPLETE)

    assert len(entries) == 2
    assert entries[0]["find_value"] == "00000000-0000-0000-0000-00000000a001"
    assert entries[0]["replace_value"]["PROD"] == "00000000-0000-0000-0000-00000000c001"
    assert entries[1]["replace_value"] == {
        "DEV": "gold-dev.sql.example.com",
        "QA": "gold-qa.sql.example.com",
        "PROD": "gold-prod.sql.example.com",
    }
    # A field after the stage block is not taken for a stage
    assert entries[1]["item_type"] == "DataPipeline"
    assert "item_type" not in entries[1]["replace_value"]


def test_complete_file_passes(coverage, repo_helpers):
    entries = repo_helpers.read_find_replace_entries(COMPLETE)
    assert coverage.coverage_problems(entries) == []


def test_missing_prod_fails_and_names_the_entry(coverage, repo_helpers):
    entries = repo_helpers.read_find_replace_entries(PROD_MISSING)
    assert coverage.coverage_problems(entries) == [
        "find_value '00000000-0000-0000-0000-00000000a002' has no PROD value"
    ]


def test_empty_stage_value_fails(coverage):
    entry = {"find_value": "x", "replace_value": {"DEV": "x", "QA": "", "PROD": "z"}}
    assert coverage.entry_problems(entry) == ["find_value 'x' has no QA value"]


def test_duplicate_find_value_fails(coverage):
    stage_values = {"DEV": "a", "QA": "b", "PROD": "c"}
    entries = [
        {"find_value": "X", "replace_value": stage_values},
        {"find_value": "x", "replace_value": stage_values},
    ]
    assert coverage.coverage_problems(entries) == ["find_value 'x' is listed more than once"]


def test_empty_file_fails(coverage):
    assert coverage.coverage_problems([]) == ["parameter.yml has no find_replace entries"]


def test_main_returns_1_when_prod_is_missing(coverage, tmp_path):
    parameter_file = tmp_path / "parameter.yml"
    parameter_file.write_text(PROD_MISSING, encoding="utf-8")
    assert coverage.main([str(parameter_file)]) == 1


def test_sample_parameter_file_covers_every_stage(coverage, repo_helpers, sample_dir):
    entries = repo_helpers.read_parameter_file(sample_dir / "deploy" / "parameter.yml")
    assert len(entries) == 5
    assert coverage.coverage_problems(entries) == []
