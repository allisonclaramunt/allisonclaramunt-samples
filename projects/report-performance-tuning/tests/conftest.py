"""Fixtures for the report performance project: the band notebook, the fake data and the perf_check tool.

No Spark is needed here: the band logic is plain Python, so these tests start fast.
"""

import csv
import sys
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parent.parent
FABRIC = PROJECT / "fabric"
DATA = PROJECT / "data"
EXPORTS = DATA / "performance_analyzer"
RESULTS = DATA / "results"
MODEL = FABRIC / "sm_inventory.SemanticModel" / "definition"

sys.path.insert(0, str(PROJECT))  # for "import perf_check"

from notebook_loader import load_notebook  # noqa: E402  (tools/ is on the path from the root conftest)


def read_csv_rows(path):
    """A CSV as a list of dicts of text; blank cells stay blank strings."""
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def number_or_none(text):
    """A CSV cell as a float; blank is None."""
    return None if str(text).strip() == "" else float(text)


def price_change_fraction(price_start, price_end):
    """The moving price change as the model computes it: a price of 0 is no price, so the change is blank (None).

    Example: price_change_fraction(4.0, 4.2) -> 0.05; price_change_fraction(0.0, 11.0) -> None
    """
    if price_start is None or price_end is None or price_start <= 0 or price_end <= 0:
        return None
    return (price_end - price_start) / price_start


@pytest.fixture(scope="module")
def bands_nb():
    return load_notebook(FABRIC / "nb_build_change_bands.Notebook")


@pytest.fixture(scope="module")
def band_rows(bands_nb):
    return bands_nb.build_band_table(bands_nb.BAND_DEFINITIONS)


@pytest.fixture(scope="module")
def stock_changes():
    return read_csv_rows(DATA / "stock_changes.csv")
