"""The promoted notebook's logic, and the pipeline and documentation files of the project."""

import pytest

from hotfix_test_support import PROJECT_DIR
from notebook_loader import load_notebook  # tools/ is on sys.path through the repository's root conftest

NOTEBOOK_DIR = PROJECT_DIR / "fabric" / "process" / "nb_transform_profitability.Notebook"


@pytest.fixture(scope="module")
def notebook():
    """The code cells of the hotfixed notebook (no Spark session needed for these helpers)."""
    return load_notebook(NOTEBOOK_DIR, spark=None)


# ---------------------------------------------------------------------------
# The hotfix itself: SAP fields found by their field code
# ---------------------------------------------------------------------------

def test_field_found_by_code_whatever_the_description(notebook):
    columns = ["net_sales_VV010", "direct_material_VV301", "Freight_In_VV302"]
    assert notebook.find_column_by_sap_field(columns, "VV301") == "direct_material_VV301"
    assert notebook.find_column_by_sap_field(columns, "vv302") == "Freight_In_VV302"
    assert notebook.find_column_by_sap_field(columns, "VV303") is None


def test_missing_field_is_reported_not_silent(notebook):
    found, missing = notebook.material_cost_columns(["direct_material_VV301", "scrap_VV303"], notebook.MATERIAL_COST_FIELDS)
    assert found == ["direct_material_VV301", "scrap_VV303"]
    assert missing == ["VV302"]


def test_two_columns_with_one_field_code_stop_the_run(notebook):
    with pytest.raises(ValueError, match="VV301"):
        notebook.find_column_by_sap_field(["old_name_VV301", "new_name_VV301"], "VV301")


def test_field_code_must_be_the_suffix(notebook):
    assert notebook.find_column_by_sap_field(["VV3010_total"], "VV301") is None


# ---------------------------------------------------------------------------
# Pipeline and documentation
# ---------------------------------------------------------------------------

def test_pipeline_has_the_approval_gates_and_the_checks():
    text = (PROJECT_DIR / "pipelines" / "promote-hotfix.yml").read_text(encoding="utf-8")
    for expected in ("trigger: none", "fetchDepth: 0", "-hotfix-release", "-hotfix-verify",
                     "promote/build_promote_branch.py", "release/prerelease_check.py", "release/deploy_scoped.py",
                     "checks/compare_before_after.py --self-test", "--is-ancestor"):
        assert expected in text, expected
    # the stages run in this order
    assert text.index("stage: PREPARE") < text.index("stage: RELEASE") < text.index("stage: VERIFY")
    assert "push --force" not in text and "push -f" not in text


def test_readme_diagrams_exist():
    readme = (PROJECT_DIR / "README.md").read_text(encoding="utf-8")
    images = [line.split("(")[1].split(")")[0] for line in readme.splitlines() if line.startswith("![")]
    assert len(images) >= 8
    for image in images:
        assert (PROJECT_DIR / image).is_file(), image
