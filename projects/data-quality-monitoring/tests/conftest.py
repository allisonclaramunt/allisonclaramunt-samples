"""Fixtures for the data-quality sample: the notebooks, the fake tables and the check rows."""

import pytest

from dq_sample_helpers import DATA, FABRIC, RUN_AT, load_csv_table, make_reader, read_check_rows


@pytest.fixture(scope="session")
def dq_nb(load_notebook):
    return load_notebook(FABRIC / "nb_run_dq_checks.Notebook")


@pytest.fixture(scope="session")
def lineage_nb(load_notebook):
    return load_notebook(FABRIC / "nb_log_lineage.Notebook")


@pytest.fixture(scope="session")
def sample_frames(spark):
    """Every fake table under data/<lakehouse>/<table>.csv, keyed by "lakehouse.table"."""
    frames = {}
    for path in sorted(DATA.glob("lh_*/*.csv")):
        frames[f"{path.parent.name}.{path.stem}"] = load_csv_table(spark, path)
    return frames


@pytest.fixture(scope="session")
def read_table(sample_frames):
    return make_reader(sample_frames)


@pytest.fixture(scope="session")
def check_rows():
    return read_check_rows()


@pytest.fixture(scope="session")
def results_by_id(dq_nb, check_rows, read_table):
    """All configured checks run once on the planted data, keyed by check_id."""
    results = dq_nb.run_checks(check_rows, read_table, "run-test", RUN_AT)
    by_id = {}
    for result in results:
        by_id[result["check_id"]] = result
    return by_id
