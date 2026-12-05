"""build_promote_branch.py on a real git repository: only the hotfix travels, and a wrong request leaves nothing behind."""

import subprocess

import pytest

from hotfix_test_support import NOTEBOOK, PIPELINE, load_project_module

SCOPE = ["fabric/process/nb_transform_profitability.Notebook/"]


@pytest.fixture(scope="module")
def promote():
    """The promotion script, loaded as a module."""
    return load_project_module("promote/build_promote_branch.py")


def show(git, repo, ref, path):
    """The content of a file at a given ref."""
    return git(repo, "show", "%s:%s" % (ref, path))


def assert_nothing_left(git, repo, branch="promote/fix-material-cost-to-qa"):
    """After a refusal: no new branch, no cherry-pick in progress, a clean tree, back on dev."""
    assert git(repo, "branch", "--list", branch) == ""
    assert not (repo / ".git" / "CHERRY_PICK_HEAD").exists()
    assert git(repo, "status", "--porcelain") == ""
    assert git(repo, "rev-parse", "--abbrev-ref", "HEAD") == "dev"


# ---------------------------------------------------------------------------
# The happy path
# ---------------------------------------------------------------------------

def test_promotes_only_the_hotfix(promote, repo, git_runner):
    git = git_runner
    qa_before = git(repo.path, "rev-parse", "qa")
    result = promote.build_promote_branch(repo.path, "fix-material-cost", [repo.hotfix[:10]], "dev", "qa", SCOPE)

    # one new commit on top of qa, and it is a copy of the hotfix
    assert result.branch == "promote/fix-material-cost-to-qa"
    assert git(repo.path, "rev-list", "--count", "qa..%s" % result.branch) == "1"
    assert [pick.original for pick in result.picks] == [repo.hotfix]
    assert result.files == [NOTEBOOK]
    # the notebook is the dev version; the orchestration file is still the qa version
    assert show(git, repo.path, result.branch, NOTEBOOK) == show(git, repo.path, "dev", NOTEBOOK)
    assert show(git, repo.path, result.branch, PIPELINE) == show(git, repo.path, "qa", PIPELINE)
    assert show(git, repo.path, result.branch, PIPELINE) != show(git, repo.path, "dev", PIPELINE)
    # the copy names its original; qa itself has not moved; we are back where we started
    assert "(cherry picked from commit %s)" % repo.hotfix in git(repo.path, "log", "-1", "--format=%B", result.branch)
    assert git(repo.path, "rev-parse", "qa") == qa_before
    assert git(repo.path, "rev-parse", "--abbrev-ref", "HEAD") == "dev"


def test_orders_commits_as_on_the_source_branch(promote, repo, git_runner, committer):
    append_line, commit_all = committer
    git = git_runner
    git(repo.path, "switch", "-q", "dev")
    append_line(repo.path, NOTEBOOK, "# second hotfix line, on top of the first")
    second = commit_all(repo.path, "fix: second part")

    # listed newest first; the script applies the oldest first
    result = promote.build_promote_branch(repo.path, "fix-material-cost", [second, repo.hotfix], "dev", "qa", SCOPE)
    assert [pick.original for pick in result.picks] == [repo.hotfix, second]
    assert show(git, repo.path, result.branch, NOTEBOOK) == show(git, repo.path, "dev", NOTEBOOK)


def test_works_from_a_detached_checkout(promote, repo, git_runner):
    """A build agent checks out a commit, not a branch; the script returns to that commit."""
    git = git_runner
    git(repo.path, "switch", "-q", "--detach", "dev")
    promote.build_promote_branch(repo.path, "fix-material-cost", [repo.hotfix], "dev", "qa", SCOPE)
    assert git(repo.path, "rev-parse", "HEAD") == git(repo.path, "rev-parse", "dev")
    assert git(repo.path, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD"


# ---------------------------------------------------------------------------
# Refusals: checked before anything is created
# ---------------------------------------------------------------------------

def test_refuses_a_commit_outside_the_scope(promote, repo, git_runner):
    with pytest.raises(promote.PromotionRefused) as refused:
        promote.build_promote_branch(repo.path, "fix-material-cost", [repo.hotfix, repo.pipeline_change],
                                     "dev", "qa", SCOPE)
    assert "touches %s, outside the allowed scope" % PIPELINE in str(refused.value)
    assert_nothing_left(git_runner, repo.path)


def test_refuses_an_in_development_file_even_inside_the_workspace_folder(promote, repo, git_runner):
    with pytest.raises(promote.PromotionRefused) as refused:
        promote.build_promote_branch(repo.path, "fix-material-cost", [repo.draft], "dev", "qa", SCOPE)
    assert "InDevelopment" in str(refused.value)
    assert_nothing_left(git_runner, repo.path)


def test_refuses_a_merge_commit(promote, repo, git_runner, committer):
    append_line, commit_all = committer
    git = git_runner
    git(repo.path, "switch", "-q", "-c", "side", "dev")
    append_line(repo.path, NOTEBOOK, "# side work")
    commit_all(repo.path, "side work")
    git(repo.path, "switch", "-q", "dev")
    git(repo.path, "merge", "-q", "--no-ff", "-m", "merge side", "side")
    merge = git(repo.path, "rev-parse", "HEAD")

    with pytest.raises(promote.PromotionRefused, match="merge commit"):
        promote.build_promote_branch(repo.path, "fix-material-cost", [merge], "dev", "qa", SCOPE)
    assert_nothing_left(git_runner, repo.path)


def test_refuses_a_commit_the_target_already_has(promote, repo, git_runner):
    # the release commit is already part of qa
    with pytest.raises(promote.PromotionRefused, match="already in 'qa'"):
        promote.build_promote_branch(repo.path, "fix-material-cost", [repo.release], "dev", "qa", ["release/", "fabric/", "shared/"])
    assert_nothing_left(git_runner, repo.path)


def test_refuses_a_hotfix_promoted_before(promote, repo, git_runner):
    """Promoted and merged once: the same change under another id is refused the second time."""
    git = git_runner
    first = promote.build_promote_branch(repo.path, "fix-material-cost", [repo.hotfix], "dev", "qa", SCOPE)
    git(repo.path, "switch", "-q", "qa")
    git(repo.path, "merge", "-q", "--no-ff", "-m", "merge the promote branch", first.branch)
    git(repo.path, "branch", "-q", "-D", first.branch)
    git(repo.path, "switch", "-q", "dev")

    with pytest.raises(promote.PromotionRefused, match="same change under another id"):
        promote.build_promote_branch(repo.path, "fix-material-cost", [repo.hotfix], "dev", "qa", SCOPE)


def test_refuses_an_unknown_commit_and_a_dirty_tree(promote, repo, committer):
    append_line, _ = committer
    with pytest.raises(promote.PromotionRefused, match="not a commit"):
        promote.build_promote_branch(repo.path, "fix-material-cost", ["0123456789abcdef"], "dev", "qa", SCOPE)
    append_line(repo.path, NOTEBOOK, "# not committed")
    with pytest.raises(promote.PromotionRefused, match="uncommitted changes"):
        promote.build_promote_branch(repo.path, "fix-material-cost", [repo.hotfix], "dev", "qa", SCOPE)


def test_refuses_a_commit_that_is_not_on_the_source_branch(promote, repo, git_runner, committer):
    append_line, commit_all = committer
    git = git_runner
    git(repo.path, "switch", "-q", "-c", "elsewhere", "qa")
    append_line(repo.path, NOTEBOOK, "# written on another branch")
    stray = commit_all(repo.path, "stray fix")
    git(repo.path, "switch", "-q", "dev")
    with pytest.raises(promote.PromotionRefused, match="not on the source branch 'dev'"):
        promote.build_promote_branch(repo.path, "fix-material-cost", [stray], "dev", "qa", SCOPE)


# ---------------------------------------------------------------------------
# A conflict is rolled back completely
# ---------------------------------------------------------------------------

def test_a_conflict_leaves_nothing_behind(promote, repo, git_runner, committer):
    append_line, commit_all = committer
    git = git_runner
    # qa got its own, different last line in the same notebook
    git(repo.path, "switch", "-q", "qa")
    append_line(repo.path, NOTEBOOK, "# a different line written directly on qa")
    commit_all(repo.path, "qa: own change to the notebook")
    git(repo.path, "switch", "-q", "dev")

    with pytest.raises(promote.PromotionRefused) as refused:
        promote.build_promote_branch(repo.path, "fix-material-cost", [repo.hotfix], "dev", "qa", SCOPE)
    assert "conflict in: %s" % NOTEBOOK in str(refused.value)
    assert_nothing_left(git, repo.path)


# ---------------------------------------------------------------------------
# Push, pull request text, command line
# ---------------------------------------------------------------------------

def test_push_reaches_a_bare_remote(promote, repo, git_runner, isolated_git):
    git = git_runner
    remote = isolated_git / "remote.git"
    git(isolated_git, "init", "-q", "--bare", str(remote))
    git(repo.path, "remote", "add", "origin", str(remote))

    code = promote.main(["--repo", str(repo.path), "--change", "fix-material-cost", "--commits", repo.hotfix,
                         "--allow", SCOPE[0], "--target-branch", "qa", "--push", "origin"])
    assert code == 0
    remote_branches = git(repo.path, "ls-remote", "--heads", "origin")
    assert "refs/heads/promote/fix-material-cost-to-qa" in remote_branches
    assert "refs/heads/qa" not in remote_branches      # only the promote branch is pushed


def test_pull_request_description(promote, repo, tmp_path):
    out = tmp_path / "pull_request.md"
    code = promote.main(["--repo", str(repo.path), "--change", "fix-material-cost", "--commits", repo.hotfix,
                         "--allow", SCOPE[0], "--target-branch", "qa", "--pr-description", str(out)])
    text = out.read_text(encoding="utf-8")
    assert code == 0
    assert "Target stage: `QA`" in text
    assert "| `%s` |" % repo.hotfix[:8] in text
    assert "- `%s`" % NOTEBOOK in text
    assert "not squash" in text


def test_command_line_refusal_and_request_file(promote, repo, tmp_path, capsys):
    request = tmp_path / "hotfix_request.yml"
    request.write_text('change: fix-material-cost\nsource_branch: dev\ncommits: ["%s", "%s"]\n'
                       'allowed_paths: ["%s"]\n' % (repo.hotfix, repo.pipeline_change, SCOPE[0]), encoding="utf-8")
    code = promote.main(["--repo", str(repo.path), "--request", str(request), "--target-branch", "qa"])
    assert code == 1
    assert "REFUSED" in capsys.readouterr().out


def test_scope_patterns(promote):
    assert promote.path_in_scope("fabric/process/a.Notebook/x.py", ["fabric/process/"])
    assert not promote.path_in_scope("fabric/processing/a.Notebook/x.py", ["fabric/process/"])
    assert promote.path_in_scope("fabric/process/a.Notebook/x.py", ["fabric/process/*.Notebook/*"])
    assert promote.paths_outside_scope(["a/x", "b/y"], ["a/"]) == ["b/y"]


def test_git_is_available():
    assert subprocess.run(["git", "--version"], capture_output=True).returncode == 0
