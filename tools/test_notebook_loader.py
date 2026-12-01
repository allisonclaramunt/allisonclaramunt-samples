"""Checks that the loader runs code cells, skips Fabric-only cells and magics, and ignores markdown."""

from notebook_loader import load_notebook

SAMPLE = """# Fabric notebook source

# METADATA ********************

# META { "kernel_info": { "name": "synapse_pyspark" } }

# MARKDOWN ********************

# # A title
# def not_code(): pass

# PARAMETERS CELL ********************

source_system = "SYS_A"

# METADATA ********************

# META { "language": "python" }

# CELL ********************

%pip install nothing
def double(x):
    return x * 2

# METADATA ********************

# META { "language": "python" }

# CELL ********************

# fabric-only
raise RuntimeError("must not run locally")
"""


def test_loader_keeps_code_and_skips_fabric_cells(tmp_path):
    item = tmp_path / "nb_demo.Notebook"
    item.mkdir()
    (item / "notebook-content.py").write_text(SAMPLE, encoding="utf-8")

    nb = load_notebook(item)

    assert nb.source_system == "SYS_A"
    assert nb.double(21) == 42
    assert not hasattr(nb, "not_code")


def test_loader_passes_injected_objects(tmp_path):
    item = tmp_path / "nb_inject.Notebook"
    item.mkdir()
    (item / "notebook-content.py").write_text(
        "# CELL ********************\n\nresult = spark + 1\n", encoding="utf-8"
    )

    nb = load_notebook(item, spark=41)

    assert nb.result == 42
