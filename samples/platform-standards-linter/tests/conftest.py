"""Fixtures of the platform-standards sample. Pure Python: no Spark, no Fabric, no network.

What is here:
    linter            tools/lint_platform.py, loaded under a name no other sample uses
    column_map        sql/column_map.py (the column-mapping procedure in Python)
    clean_workspace   fixtures/workspace_clean, used as it is
    bad_workspace     a copy of fixtures/workspace_bad with its hard-coded ID planted
    planted_id        the ID planted in that copy

Why the hard-coded ID is planted at test time: the repository's own push scan blocks every GUID
that is not an all-zero placeholder, which is the same rule (DEP-01) the linter enforces. The stored
fixture holds the marker @@HARDCODED_ID@@ instead, and the copy gets a made-up GUID.
"""

import importlib.util
import shutil
import sys
import uuid
from pathlib import Path

import pytest

SAMPLE_DIR = Path(__file__).resolve().parent.parent
FIXTURES_DIR = SAMPLE_DIR / "fixtures"
PLANTED_MARKER = "@@HARDCODED_ID@@"


def load_sample_module(relative_path):
    """Load one module of this sample by path, under a unique name.

    Example: load_sample_module("tools/lint_platform.py").is_placeholder_guid("00000000-0000-0000-0000-000000000000") -> True
    """
    path = SAMPLE_DIR / relative_path
    name = "std_sample_" + path.stem
    # Step 1: reuse it when it is already loaded
    if name in sys.modules:
        return sys.modules[name]
    # Step 2: load it from its file
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def make_planted_id():
    """A made-up, stable GUID that is not a placeholder (a name-based UUID, so it is the same on every run)."""
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, "workspace.example"))


def replace_marker(folder, marker, value):
    """Replace a marker in every text file under a folder. Example: replace_marker(tmp, "@@X@@", "abc")."""
    for path in sorted(Path(folder).rglob("*")):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        if marker in text:
            path.write_text(text.replace(marker, value), encoding="utf-8")


@pytest.fixture(scope="session")
def linter():
    """The linter module."""
    return load_sample_module("tools/lint_platform.py")


@pytest.fixture(scope="session")
def column_map():
    """The column-mapping logic, before and after the fix."""
    return load_sample_module("sql/column_map.py")


@pytest.fixture(scope="session")
def sample_dir():
    """The sample folder."""
    return SAMPLE_DIR


@pytest.fixture(scope="session")
def clean_workspace():
    """The clean export, read in place."""
    return FIXTURES_DIR / "workspace_clean"


@pytest.fixture(scope="session")
def planted_id():
    """The hard-coded ID planted in the bad copy."""
    return make_planted_id()


EMPTY_CONFIG = {
    "config/load_table.csv": "load_id,source_system,source_table,load_mode,row_filter,owner_pipeline,is_active\n",
    "config/gold_table.csv": "table_name,subject_area,is_active\n",
    "config/dq_check.csv": "check_id,target_table,check_type,check_rule,is_active\n",
}


def platform_text(item_type, display_name, logical_id):
    """The .platform file of an item. Example: platform_text("Notebook", "nb_load_sales", "00000000-0000-0000-0000-000000011901")."""
    return (
        '{\n'
        '  "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",\n'
        '  "metadata": { "type": "%s", "displayName": "%s" },\n'
        '  "config": { "version": "2.0", "logicalId": "%s" }\n'
        '}\n'
    ) % (item_type, display_name, logical_id)


@pytest.fixture(scope="session")
def platform():
    """Builds .platform text: platform("Notebook", "nb_load_sales", "00000000-0000-0000-0000-000000011901")."""
    return platform_text


@pytest.fixture
def make_workspace(tmp_path):
    """Write a small workspace export from {relative path: text}; empty config CSVs fill the gaps.

    Example: make_workspace({"config/load_table.csv": "..."}) -> the export's root folder
    """

    def _make(files):
        root = tmp_path / "workspace"
        (root / "fabric").mkdir(parents=True, exist_ok=True)
        # Step 1: the empty config files, then the test's own files on top
        all_files = dict(EMPTY_CONFIG)
        all_files.update(files)
        for relative_path, text in all_files.items():
            path = root / relative_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return root

    return _make


@pytest.fixture
def bad_workspace(tmp_path, planted_id):
    """A fresh copy of the bad export per test, with the hard-coded ID planted."""
    target = tmp_path / "workspace_bad"
    shutil.copytree(str(FIXTURES_DIR / "workspace_bad"), str(target))
    replace_marker(target, PLANTED_MARKER, planted_id)
    return target
