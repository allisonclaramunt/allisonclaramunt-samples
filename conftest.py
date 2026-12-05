"""Shared pytest fixtures for every sample: a local SparkSession and the notebook loader."""

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT / "tools"))

from notebook_loader import load_notebook as _load_notebook  # noqa: E402


@pytest.fixture(scope="session")
def spark():
    """One local SparkSession for the whole test run (2 cores, UTC, small shuffle)."""
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    # Windows: bind driver and Python workers to the loopback address, so workers can always connect back
    os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")
    from pyspark.sql import SparkSession

    session = (
        SparkSession.builder.master("local[1]")
        .appName("fabric-portfolio")
        .config("spark.sql.shuffle.partitions", "2")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.enabled", "false")
        .config("spark.driver.memory", "2g")
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .getOrCreate()
    )
    yield session
    session.stop()


@pytest.fixture(scope="session")
def load_notebook(spark):
    """Load a Fabric notebook's local cells, with `spark` already defined for them."""

    def _load(path, **injected):
        injected.setdefault("spark", spark)
        return _load_notebook(path, **injected)

    return _load
