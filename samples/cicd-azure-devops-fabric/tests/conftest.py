"""Fixtures of the CI/CD sample: the sample folder and a loader for its Python modules.

The tests are pure Python: no Spark, no Fabric, no network, no PyYAML.
"""

import importlib.util
import sys
from pathlib import Path

import pytest

SAMPLE_DIR = Path(__file__).resolve().parent.parent


def load_sample_module(relative_path):
    """Load one module of this sample by its path, under a name no other sample uses.

    Example: load_sample_module("checks/check_item_names.py").is_valid_item_name("nb_a", "Notebook") -> True
    """
    path = SAMPLE_DIR / relative_path
    # Step 1: the module's folder goes on sys.path, so its own helper imports resolve
    folder = str(path.parent)
    if folder not in sys.path:
        sys.path.insert(0, folder)
    # Step 2: load it once, under a unique name
    name = "cicd_sample_" + path.stem
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def sample_dir():
    """The sample folder (the repository root of the release)."""
    return SAMPLE_DIR


@pytest.fixture(scope="session")
def sample_module():
    """The module loader, as a fixture."""
    return load_sample_module


def write_item(items_dir, folder_name, item_type, logical_id, files):
    """Write one fake item folder: .platform plus the given content files.

    Example: write_item(tmp, "nb_a.Notebook", "Notebook", "00000000-0000-0000-0000-000000000101",
                        {"notebook-content.py": "# Fabric notebook source\\n"})
    """
    folder = Path(items_dir) / folder_name
    folder.mkdir(parents=True)
    display_name = folder_name.rpartition(".")[0]
    platform = (
        '{"metadata": {"type": "%s", "displayName": "%s"}, '
        '"config": {"version": "2.0", "logicalId": "%s"}}' % (item_type, display_name, logical_id)
    )
    (folder / ".platform").write_text(platform, encoding="utf-8")
    for file_name, text in files.items():
        (folder / file_name).write_text(text, encoding="utf-8")
    return folder


@pytest.fixture
def item_writer():
    """write_item, as a fixture."""
    return write_item
