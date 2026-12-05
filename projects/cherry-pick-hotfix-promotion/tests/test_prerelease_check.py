"""prerelease_check.py: the list of what a scoped release would publish, and every reason to stop before it."""

import pytest

from hotfix_test_support import NOTEBOOK, PIPELINE, load_project_module

OLD_FOLDER_PATTERN = "^InDevelopment/"     # written without the leading slash fabric-cicd puts in front


@pytest.fixture(scope="module")
def check():
    """The pre-release check, loaded as a module."""
    return load_project_module("release/prerelease_check.py")


@pytest.fixture
def qa_scope(check):
    """A fresh copy of the QA scope of release/release_scope.yml."""
    return check.load_scope("QA")


def names(items):
    return sorted("%s.%s" % (item.name, item.type) for item in items)


# ---------------------------------------------------------------------------
# What the release would publish
# ---------------------------------------------------------------------------

def test_qa_scope_publishes_the_process_folder_only(check, qa_scope, project_dir):
    result = check.evaluate(qa_scope, project_dir)
    assert result.failures == []
    assert names(result.publish) == ["nb_load_silver_sales.Notebook", "nb_transform_profitability.Notebook"]
    # the two drafts are left out by the folder pattern; the orchestration folder is not even read
    assert sorted(item.name for item, _ in result.left_out) == ["nb_draft_forecast", "nb_draft_margin_check"]
    assert all("folder /InDevelopment excluded" in reason for _, reason in result.left_out)
    assert not any("orchestrate" in item.rel_dir for item in result.publish)


def test_folder_path_has_a_leading_slash(check, project_dir):
    items = check.find_items(project_dir / "fabric" / "process", project_dir)
    paths = {item.name: item.folder_path for item in items}
    assert paths["nb_draft_forecast"] == "/InDevelopment"
    assert paths["nb_transform_profitability"] == ""


def test_a_folder_pattern_that_matches_nothing_is_caught(check, qa_scope, project_dir):
    """The pattern without the leading slash excludes nothing: every draft would be published."""
    qa_scope["folder_exclude_regex"] = OLD_FOLDER_PATTERN
    result = check.evaluate(qa_scope, project_dir)
    assert names(result.publish) == ["nb_draft_forecast.Notebook", "nb_draft_margin_check.Notebook",
                                     "nb_load_silver_sales.Notebook", "nb_transform_profitability.Notebook"]
    assert len(result.failures) == 2
    assert all("in-development item" in failure and OLD_FOLDER_PATTERN in failure for failure in result.failures)


def test_in_development_is_tested_by_path_at_any_depth(check):
    item = check.Item("nb_x", "Notebook", "/team/InDevelopment/anna", "fabric/process/team/InDevelopment/anna/nb_x.Notebook")
    assert check.is_in_development(item, ["InDevelopment"])
    assert not check.is_in_development(item._replace(folder_path="/team"), ["InDevelopment"])


def test_items_to_include_narrows_the_release(check, qa_scope, project_dir):
    qa_scope["items_to_include"] = ["nb_transform_profitability.Notebook"]
    result = check.evaluate(qa_scope, project_dir)
    assert names(result.publish) == ["nb_transform_profitability.Notebook"]
    assert result.failures == []

    qa_scope["items_to_include"] = ["nb_typo.Notebook"]
    assert any("nb_typo.Notebook" in failure for failure in check.evaluate(qa_scope, project_dir).failures)


# ---------------------------------------------------------------------------
# The hotfix must travel with the release
# ---------------------------------------------------------------------------

def test_hotfix_files_inside_the_scope(check, qa_scope, project_dir):
    result = check.evaluate(qa_scope, project_dir, changed_paths=[NOTEBOOK, "release/deploy_scoped.py"])
    assert result.failures == []
    assert result.changed == {"fabric/process/nb_transform_profitability.Notebook"}
    report = "\n".join(check.report_lines(qa_scope, result))
    assert "nb_transform_profitability.Notebook" in report and "changed by the hotfix" in report
    assert "republished, same content" in report


def test_a_change_in_another_workspace_folder_fails(check, qa_scope, project_dir):
    result = check.evaluate(qa_scope, project_dir, changed_paths=[NOTEBOOK, PIPELINE])
    assert result.failures == ["the hotfix changes %s but the release only publishes fabric/process" % PIPELINE]


def test_a_changed_item_the_filters_leave_out_fails(check, qa_scope, project_dir):
    draft = "fabric/process/InDevelopment/nb_draft_forecast.Notebook/notebook-content.py"
    result = check.evaluate(qa_scope, project_dir, changed_paths=[draft])
    assert result.failures == ["the hotfix changes nb_draft_forecast.Notebook but the release filters leave it out"]


# ---------------------------------------------------------------------------
# Deletions and release files
# ---------------------------------------------------------------------------

def test_orphans_are_deleted_only_when_the_scope_says_so(check, qa_scope, project_dir):
    inventory = [{"name": "nb_load_silver_sales", "type": "Notebook"},
                 {"name": "nb_fixed_by_hand", "type": "Notebook"},
                 {"name": "lh_gold", "type": "Lakehouse"}]
    kept = check.evaluate(qa_scope, project_dir, inventory=inventory)
    assert kept.failures == [] and kept.would_delete == []
    assert any("nb_fixed_by_hand.Notebook" in note for note in kept.notes)

    qa_scope["unpublish_orphans"] = True
    deleting = check.evaluate(qa_scope, project_dir, inventory=inventory)
    assert deleting.would_delete == ["nb_fixed_by_hand.Notebook"]     # the lakehouse type is not in scope
    assert deleting.failures == ["the release would delete nb_fixed_by_hand.Notebook from the target workspace"]


def test_release_files_missing_on_the_production_branch(check, repo):
    """prod was branched before the release files existed: the check names all three."""
    prod_scope = check.load_scope("PROD")
    missing = check.missing_release_files(repo.path, prod_scope["required_release_files"], ref="prod")
    assert missing == ["release/deploy_scoped.py", "release/release_scope.yml", "fabric/process/parameter.yml"]
    assert check.missing_release_files(repo.path, prod_scope["required_release_files"], ref="qa") == []


def test_release_files_missing_in_the_working_tree(check, qa_scope, tmp_path):
    (tmp_path / "fabric" / "process").mkdir(parents=True)
    result = check.evaluate(qa_scope, tmp_path)
    assert len([f for f in result.failures if f.startswith("release file")]) == 3


# ---------------------------------------------------------------------------
# The scope file and the command line
# ---------------------------------------------------------------------------

def test_an_empty_pattern_is_refused(check, tmp_path):
    scope_file = tmp_path / "scope.yml"
    scope_file.write_text('QA:\n  target_branch: qa\n  workspace_folder: process\n  workspace_id: "x"\n'
                          '  environment: QA\n  item_types_in_scope: [Notebook]\n'
                          '  folder_exclude_regex: ""\n  item_exclude_regex: "^$"\n', encoding="utf-8")
    with pytest.raises(check.ScopeError, match="folder_exclude_regex is empty"):
        check.load_scope("QA", scope_file)
    assert check.main(["--stage", "QA", "--scope", str(scope_file)]) == 2


def test_command_line_on_the_project(check, project_dir, capsys):
    assert check.main(["--stage", "QA", "--repo", str(project_dir)]) == 0
    out = capsys.readouterr().out
    assert "WOULD PUBLISH (2):" in out and "0 FAIL" in out


def test_command_line_on_a_promote_branch(check, repo, git_runner):
    """In the pipeline: the promote branch is checked against the target branch it came from."""
    promote = load_project_module("promote/build_promote_branch.py")
    result = promote.build_promote_branch(repo.path, "fix-material-cost", [repo.hotfix], "dev", "qa",
                                          ["fabric/process/"])
    git_runner(repo.path, "switch", "-q", result.branch)
    assert check.main(["--stage", "QA", "--repo", str(repo.path), "--changed-from", "qa"]) == 0
