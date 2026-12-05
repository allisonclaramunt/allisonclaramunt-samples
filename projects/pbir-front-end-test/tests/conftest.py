"""Fixtures of the PBIR front-end test sample: its modules, the clean report, the defects copy and the model.

The tests are pure Python: no Spark, no Fabric, no Power BI, no network.
"""

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

SAMPLE_DIR = Path(__file__).resolve().parent.parent
CLEAN_REPORT = SAMPLE_DIR / "fabric" / "rep_plant_output.Report"
DEFECTS_REPORT = SAMPLE_DIR / "tests" / "fixtures" / "rep_plant_output_defects.Report"
MODEL = SAMPLE_DIR / "fabric" / "sm_plant_output.SemanticModel"


def load_sample_module(relative_path):
    """Load one module of this sample by its path, under a name no other sample uses.

    Example: load_sample_module("checks/front_end_test.py").CHECKS -> ("field", "matrix", ...)
    """
    path = SAMPLE_DIR / relative_path
    # Step 1: the module's folder goes on sys.path, so its own helper imports resolve
    folder = str(path.parent)
    if folder not in sys.path:
        sys.path.insert(0, folder)
    # Step 2: load it once, under a unique name
    name = "pbir_fe_sample_" + path.stem
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def edit_visual(report_dir, page, visual, change):
    """Load one visual.json of a report copy, let change(data) edit it, and write it back."""
    path = Path(report_dir) / "definition" / "pages" / page / "visuals" / visual / "visual.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


@pytest.fixture(scope="session")
def fe():
    return load_sample_module("checks/front_end_test.py")


@pytest.fixture(scope="session")
def pbir():
    return load_sample_module("checks/pbir_report.py")


@pytest.fixture(scope="session")
def tmdl():
    return load_sample_module("checks/tmdl_model.py")


@pytest.fixture(scope="session")
def model(tmdl):
    return tmdl.read_model(MODEL)


@pytest.fixture(scope="session")
def clean_report(pbir):
    return pbir.read_report(CLEAN_REPORT)


@pytest.fixture(scope="session")
def defects_report(pbir):
    return pbir.read_report(DEFECTS_REPORT)


@pytest.fixture(scope="session")
def change_visual():
    """edit_visual as a fixture, so a test can plant a problem in its report copy."""
    return edit_visual


@pytest.fixture
def report_copy(tmp_path):
    """A writable copy of the clean report, for tests that plant one problem of their own."""
    target = tmp_path / "rep_copy.Report"
    shutil.copytree(str(CLEAN_REPORT), str(target))
    return target
