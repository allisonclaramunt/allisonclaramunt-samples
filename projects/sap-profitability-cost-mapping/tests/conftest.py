"""Fixtures for the profitability cost-mapping project: its notebooks, the old transformation and the fake CO-PA data."""

import sys
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

from checks import local_inputs as inputs  # noqa: E402
from legacy.old_name_based import old_transform_profitability  # noqa: E402


@pytest.fixture(scope="module")
def transform_nb(load_notebook):
    return load_notebook(inputs.FABRIC / "nb_transform_profitability.Notebook")


@pytest.fixture(scope="module")
def old_transform(transform_nb):
    """The old name-based transformation, with the same signature as the new one."""
    return lambda df, kpi_rows, system: old_transform_profitability(transform_nb, df, kpi_rows, system)


@pytest.fixture(scope="module")
def kpi_rows():
    return inputs.read_kpi_rows()


@pytest.fixture(scope="module")
def rule():
    return inputs.read_rule()


@pytest.fixture(scope="module")
def silver(spark):
    """silver(system, column_map_file) -> the Silver rows of one system, named with that column map."""
    return lambda system, column_map_file: inputs.silver_frame(spark, system, column_map_file)
