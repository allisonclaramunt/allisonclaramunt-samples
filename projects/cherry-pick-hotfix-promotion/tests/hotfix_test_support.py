"""Shared helpers of the hotfix promotion tests: paths, the module loader and the template git repository.

A plain module (not conftest), so the tests import it by a name no other project uses.
"""

import importlib.util
import shutil
import subprocess
import sys
from collections import namedtuple
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
NOTEBOOK = "fabric/process/nb_transform_profitability.Notebook/notebook-content.py"
PIPELINE = "fabric/orchestrate/pl_orchestrate_profitability.DataPipeline/pipeline-content.json"
DRAFT = "fabric/process/InDevelopment/nb_draft_forecast.Notebook/notebook-content.py"
RELEASE_FILES = ("release/deploy_scoped.py", "release/release_scope.yml", "release/release_scope.py",
                 "release/prerelease_check.py", "fabric/process/parameter.yml", "fabric/orchestrate/parameter.yml")

Repo = namedtuple("Repo", "path base release hotfix pipeline_change draft")


def load_project_module(relative_path):
    """Load one module of this project by its path, under a name no other project uses.

    Example: load_project_module("promote/build_promote_branch.py").promote_branch_name("fix", "qa") -> "promote/fix-to-qa"
    """
    path = PROJECT_DIR / relative_path
    name = "hotfix_promotion_" + path.stem
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def git(repo, *args):
    """Run git in repo and return its output; fail the test with git's message if it fails."""
    result = subprocess.run(["git"] + list(args), cwd=str(repo), capture_output=True, text=True)
    assert result.returncode == 0, "git %s: %s" % (" ".join(args), result.stderr)
    return result.stdout.strip()


def append_line(repo, relative_path, line):
    """Append one line to a file of the repository."""
    path = Path(repo) / relative_path
    with open(str(path), "a", encoding="utf-8", newline="\n") as handle:
        handle.write(line + "\n")


def commit_all(repo, message):
    """Stage everything and commit; return the commit id."""
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


GIT_ENVIRONMENT = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Test Author", "GIT_AUTHOR_EMAIL": "noreply@example.com",
    "GIT_COMMITTER_NAME": "Test Author", "GIT_COMMITTER_EMAIL": "noreply@example.com",
}


def build_template_repo(path):
    """Build the repository once; each test gets its own copy (git is slow to start on some machines).

    History (oldest first):
        base      fabric/ items without the release files       <- prod (has no release files yet)
        release   release/ scripts and the parameter.yml files   <- qa
        on dev:   pipeline_change (orchestrate), hotfix (process notebook), draft (InDevelopment)
    """
    path.mkdir()
    git(path, "init", "-q", "-b", "dev")
    git(path, "config", "core.autocrlf", "false")

    # base: the Fabric items only
    shutil.copytree(str(PROJECT_DIR / "fabric"), str(path / "fabric"))
    for name in ("fabric/process/parameter.yml", "fabric/orchestrate/parameter.yml"):
        (path / name).unlink()
    base = commit_all(path, "base: Fabric items")
    git(path, "branch", "prod")

    # release: the files the scoped release needs
    for name in RELEASE_FILES:
        target = path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(str(PROJECT_DIR / name), str(target))
    shutil.copytree(str(PROJECT_DIR / "shared"), str(path / "shared"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    release = commit_all(path, "release files")
    git(path, "branch", "qa")

    # dev moves on: one change in orchestration, the hotfix, one draft
    pipeline_file = path / PIPELINE
    pipeline_file.write_text(pipeline_file.read_text(encoding="utf-8").replace('"0.02:00:00"', '"0.03:00:00"'),
                             encoding="utf-8")
    pipeline_change = commit_all(path, "orchestration: new schedule")
    append_line(path, NOTEBOOK, "# hotfix: material cost found by SAP field code")
    hotfix = commit_all(path, "fix: material cost by SAP field code")
    append_line(path, DRAFT, "# more draft work")
    draft = commit_all(path, "draft: forecast")
    return Repo(path, base, release, hotfix, pipeline_change, draft)
