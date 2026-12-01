"""convert_notebook.py: cells, mssparkutils, paths, magics, Synapse-only APIs, and the committed target notebooks."""

import json

import pytest

from mig_paths import CURRENT, SAMPLE, TARGET  # also puts migration/ on sys.path

import convert_notebook as cn  # noqa: E402
from fabric_items import check_item, find_items, logical_ids_by_type  # noqa: E402

RAW = "abfss://raw@stcontosolake.dfs.core.windows.net"


def ipynb(*cells):
    """A tiny Synapse notebook. A cell is ("markdown" | "code" | "parameters", text)."""
    built = []
    for kind, text in cells:
        cell = {"cell_type": "markdown" if kind == "markdown" else "code", "metadata": {}, "source": text.splitlines(True)}
        if kind == "parameters":
            cell["metadata"]["tags"] = ["parameters"]
        built.append(cell)
    return {"metadata": {"a365ComputeOptions": {"name": "sp_medium"}}, "cells": built}


def code_cells(content):
    """The code of each CELL / PARAMETERS CELL block of a notebook-content.py text."""
    blocks = content.split("********************")
    cells = []
    for marker, body in zip(blocks[:-1], blocks[1:]):
        if marker.rstrip().endswith("# CELL") or marker.rstrip().endswith("# PARAMETERS CELL"):
            cells.append(body.split("# METADATA")[0].strip("\n"))
    return cells


@pytest.fixture(scope="module")
def clean_nb(mapping):
    path = CURRENT / "notebooks" / "nb_clean_erp_table.ipynb"
    return cn.convert_notebook("nb_clean_erp_table", json.loads(path.read_text(encoding="utf-8")), mapping)


@pytest.fixture(scope="module")
def build_nb(mapping):
    path = CURRENT / "notebooks" / "nb_build_sales_items.ipynb"
    return cn.convert_notebook("nb_build_sales_items", json.loads(path.read_text(encoding="utf-8")), mapping)


def test_cells_keep_their_kind_and_markdown_lines_start_with_hash(mapping):
    result = cn.convert_notebook("nb_x", ipynb(("markdown", "# Title\n\nText"), ("parameters", 'a = "1"'), ("code", "b = 2")), mapping)
    content = result["content"]
    assert "# MARKDOWN ********************\n\n# # Title\n# \n# Text" in content
    assert '# PARAMETERS CELL ********************\n\na = "1"' in content
    assert "# CELL ********************\n\nb = 2" in content
    assert content.count("# METADATA ********************") == 3  # the header + one per code cell


def test_mssparkutils_becomes_notebookutils(clean_nb):
    content = clean_nb["content"]
    assert "mssparkutils" not in content
    assert "from notebookutils import" not in content
    assert "notebookutils.fs.exists(raw_path)" in content
    assert "notebookutils.notebook.exit(" in content


def test_data_lake_paths_become_onelake_paths(clean_nb, mapping):
    content = clean_nb["content"]
    assert ".dfs.core.windows.net" not in content
    assert 'RAW_ROOT = "%s/erp"' % mapping["paths"][RAW] in content
    assert clean_nb["manual_review"] == []


def test_unmapped_path_goes_to_review(mapping):
    result = cn.convert_notebook("nb_x", ipynb(("code", 'p = "abfss://archive@stother.dfs.core.windows.net/x"')), mapping)
    findings = [line["finding"] for line in result["manual_review"]]
    assert findings[0].startswith("data-lake path not in the mapping: abfss://archive@stother")


def test_cells_that_touch_fabric_are_tagged_fabric_only(clean_nb):
    cells = code_cells(clean_nb["content"])
    tagged = [c for c in cells if c.startswith("# fabric-only")]
    untagged = [c for c in cells if not c.startswith("# fabric-only")]
    assert any("spark.read.parquet" in c for c in tagged)
    assert any("RAW_ROOT" in c for c in tagged)
    assert any("def trim_strings" in c for c in untagged)  # plain functions stay loadable by the tests


def test_sql_cell_becomes_a_sparksql_cell(build_nb):
    content = build_nb["content"]
    assert "# MAGIC %%sql\n# MAGIC SELECT currency" in content
    assert '"language": "sparksql"' in content


def test_configure_is_kept_and_listed_for_review(build_nb):
    assert "%%configure -f" in build_nb["content"]
    assert ("%%configure session settings", "Medium") in [(l["finding"], l["effort"]) for l in build_nb["manual_review"]]


def test_synapse_connector_is_kept_marked_and_listed(build_nb):
    lines = [l for l in build_nb["manual_review"] if "synapsesql" in l["finding"]]
    assert len(lines) == 1 and lines[0]["effort"] == "High"
    assert "# MANUAL REVIEW: Synapse dedicated-pool connector (synapsesql)." in build_nb["content"]


@pytest.mark.parametrize("code, finding, effort", [
    ('key = mssparkutils.credentials.getSecret("kv-sales", "erp-key", "ls_keyvault")', "getSecret with a linked service", "High"),
    ("token = TokenLibrary.getConnectionString('ls_x')", "TokenLibrary (Synapse only)", "High"),
    ("%run nb_shared_helpers", "%run line magic", "Medium"),
    ("%pip install openpyxl", "%pip line magic", "Medium"),
    ("%%csharp\nvar x = 1;", "%%csharp has no Fabric equivalent", "High"),
])
def test_synapse_only_features_are_flagged(mapping, code, finding, effort):
    result = cn.convert_notebook("nb_x", ipynb(("code", code)), mapping)
    assert (finding, effort) in [(l["finding"], l["effort"]) for l in result["manual_review"]]


def test_getsecret_with_vault_and_name_only_is_fine(mapping):
    result = cn.convert_notebook("nb_x", ipynb(("code", 'k = mssparkutils.credentials.getSecret("https://kv/", "erp-key")')), mapping)
    assert [l["finding"] for l in result["manual_review"]] == ["notebook has no logicalId in the mapping"]


def test_pyspark_magic_is_dropped(mapping):
    result = cn.convert_notebook("nb_x", ipynb(("code", "%%pyspark\nx = 1")), mapping)
    assert code_cells(result["content"]) == ["x = 1"]


def test_committed_target_is_the_converter_output(tmp_path, mapping):
    """target/fabric holds exactly what the converter writes; regenerate with: python migration/convert_notebook.py"""
    cn.convert_all(CURRENT / "notebooks", mapping, tmp_path)
    generated = sorted(p for p in tmp_path.rglob("*") if p.is_file())
    assert len(generated) == 4
    for path in generated:
        committed = TARGET / "fabric" / path.relative_to(tmp_path)
        assert committed.read_text(encoding="utf-8") == path.read_text(encoding="utf-8"), committed


def test_converted_notebooks_pass_the_fabric_item_checks():
    items = find_items(SAMPLE)
    index = logical_ids_by_type(items)
    notebooks = [i for i in items if i.suffix == ".Notebook"]
    assert len(notebooks) == 3
    for item in notebooks:
        assert check_item(item, index) == [], item.name
