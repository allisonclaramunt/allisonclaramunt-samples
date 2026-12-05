"""Fixtures of the hotfix promotion project: a module loader and a throwaway git repository.

The tests are pure Python plus the real git command line: no Spark, no Fabric, no network.
Every git repository lives in pytest's temp folder and uses an empty git configuration, so the
user's global settings (hooks, signing, line endings) never change a result.
"""

import os
import shutil

import pytest

from hotfix_test_support import (  # noqa: F401
    GIT_ENVIRONMENT, PROJECT_DIR, append_line, build_template_repo, commit_all, git, load_project_module,
)


@pytest.fixture(scope="session")
def project_module():
    """The module loader, as a fixture."""
    return load_project_module


@pytest.fixture(scope="session")
def project_dir():
    """The project folder (it plays the repository root)."""
    return PROJECT_DIR


@pytest.fixture(scope="session")
def isolated_git_session(tmp_path_factory):
    """An empty git configuration and a fixed identity for every git call of the test run (restored after)."""
    folder = tmp_path_factory.mktemp("git_home")
    empty_config = folder / "empty.gitconfig"
    empty_config.write_text("", encoding="utf-8")
    values = dict(GIT_ENVIRONMENT, GIT_CONFIG_GLOBAL=str(empty_config))
    saved = {name: os.environ.get(name) for name in values}
    os.environ.update(values)
    yield folder
    for name, value in saved.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


@pytest.fixture(scope="session")
def template_repo(isolated_git_session):
    """The repository, built once per test run."""
    return build_template_repo(isolated_git_session / "template")


@pytest.fixture
def isolated_git(isolated_git_session, tmp_path):
    """The test's own temp folder, with the isolated git settings active."""
    return tmp_path


@pytest.fixture
def repo(template_repo, isolated_git):
    """A fresh copy of the template repository for one test (same commit ids)."""
    path = isolated_git / "repo"
    shutil.copytree(str(template_repo.path), str(path))
    return template_repo._replace(path=path)


@pytest.fixture
def git_runner():
    """The git helper, as a fixture."""
    return git


@pytest.fixture
def committer():
    """(append_line, commit_all), as a fixture."""
    return append_line, commit_all
