"""Small, named wrappers around the git command line, used by the promotion and the release checks.

Every function runs one git command in a given repository folder and returns plain Python values.
Nothing here pushes, unless push_branch is called on purpose.

Example:
    head = current_ref("C:/repo")            # "dev", or a commit id when HEAD is detached
    files = files_of_commit("C:/repo", "a1b2c3d")
"""

import subprocess


class GitError(Exception):
    """A git command failed. The message holds the command and git's own error text."""


def run_git(repo, *args, check=True):
    """Run 'git <args>' in repo and return its standard output, stripped.

    Example: run_git(".", "rev-parse", "HEAD") -> "a1b2c3d4..."
    """
    result = subprocess.run(
        ["git"] + list(args), cwd=str(repo), capture_output=True, text=True, encoding="utf-8",
    )
    if check and result.returncode != 0:
        raise GitError("git %s failed: %s" % (" ".join(args), (result.stderr or result.stdout).strip()))
    return result.stdout.strip()


def git_succeeds(repo, *args):
    """True when 'git <args>' ends with exit code 0 (used for yes / no questions to git).

    Example: git_succeeds(".", "rev-parse", "--verify", "--quiet", "refs/heads/qa") -> True
    """
    result = subprocess.run(["git"] + list(args), cwd=str(repo), capture_output=True, text=True)
    return result.returncode == 0


def resolve_commit(repo, ref):
    """The full commit id of a branch, tag or short id; GitError if it does not exist.

    Example: resolve_commit(".", "a1b2c3d") -> "a1b2c3d4e5f6..."
    """
    if not git_succeeds(repo, "rev-parse", "--verify", "--quiet", ref + "^{commit}"):
        raise GitError("'%s' is not a commit in this repository" % ref)
    return run_git(repo, "rev-parse", ref + "^{commit}")


def branch_exists(repo, branch):
    """True when a local branch with this name exists.

    Example: branch_exists(".", "qa") -> True
    """
    return git_succeeds(repo, "rev-parse", "--verify", "--quiet", "refs/heads/" + branch)


def current_ref(repo):
    """The branch that is checked out, or the commit id when HEAD is detached (as on a build agent).

    Example: current_ref(".") -> "dev"
    """
    name = run_git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    return run_git(repo, "rev-parse", "HEAD") if name == "HEAD" else name


def switch_to(repo, ref):
    """Check out a branch, or a commit (detached) when ref is not a branch name.

    Example: switch_to(".", "dev")
    """
    if branch_exists(repo, ref):
        run_git(repo, "switch", ref)
    else:
        run_git(repo, "switch", "--detach", ref)


def has_uncommitted_changes(repo):
    """True when the working tree or the index holds changes that a cherry-pick could mix in.

    Example: has_uncommitted_changes(".") -> False
    """
    return bool(run_git(repo, "status", "--porcelain", "--untracked-files=no"))


def parents_of(repo, commit):
    """The parent commit ids of one commit (two or more = a merge commit).

    Example: parents_of(".", "a1b2c3d") -> ["9f8e7d6..."]
    """
    line = run_git(repo, "rev-list", "--parents", "-n", "1", commit).split()
    return line[1:]


def files_of_commit(repo, commit):
    """Every path a (non-merge) commit adds, changes or deletes; a rename gives both paths.

    Example: files_of_commit(".", "a1b2c3d") -> ["fabric/process/nb_a.Notebook/notebook-content.py"]
    """
    out = run_git(repo, "diff-tree", "-r", "--root", "--no-commit-id", "--name-only", "--no-renames", commit)
    return [line for line in out.splitlines() if line]


def is_ancestor(repo, commit, branch):
    """True when the commit is already part of the branch's history.

    Example: is_ancestor(".", "a1b2c3d", "qa") -> False
    """
    return git_succeeds(repo, "merge-base", "--is-ancestor", commit, branch)


def has_equivalent_change(repo, commit, branch):
    """True when the branch already holds the same change under another id (an earlier cherry-pick).

    'git cherry <branch> <commit> <commit>^' prints '- <id>' when an equal patch is in the branch.
    Example: has_equivalent_change(".", "a1b2c3d", "qa") -> False
    """
    parents = parents_of(repo, commit)
    if not parents:
        return False
    out = run_git(repo, "cherry", branch, commit, parents[0])
    return any(line.startswith("-") for line in out.splitlines())


def history_order(repo, branch):
    """Commit ids of a branch from oldest to newest, as a dict id -> position.

    Example: history_order(".", "dev") -> {"9f8e...": 0, "a1b2...": 1}
    """
    ids = run_git(repo, "rev-list", "--reverse", "--topo-order", branch).splitlines()
    return {commit: position for position, commit in enumerate(ids)}


def conflicting_files(repo):
    """Paths left in conflict by a failed cherry-pick.

    Example: conflicting_files(".") -> ["fabric/process/nb_a.Notebook/notebook-content.py"]
    """
    out = run_git(repo, "diff", "--name-only", "--diff-filter=U", check=False)
    return [line for line in out.splitlines() if line]


def commits_between(repo, base, tip):
    """Commit ids that tip has and base does not, oldest first.

    Example: commits_between(".", "qa", "promote/fix-to-qa") -> ["c3d4..."]
    """
    out = run_git(repo, "rev-list", "--reverse", base + ".." + tip)
    return [line for line in out.splitlines() if line]


def files_between(repo, base, tip):
    """Paths whose content differs between two commits.

    Example: files_between(".", "qa", "promote/fix-to-qa") -> ["fabric/process/nb_a.Notebook/notebook-content.py"]
    """
    out = run_git(repo, "diff", "--name-only", "--no-renames", base, tip)
    return [line for line in out.splitlines() if line]


def commit_message(repo, commit):
    """The full message of one commit.

    Example: commit_message(".", "c3d4") -> "fix: material cost ...\\n\\n(cherry picked from commit a1b2...)"
    """
    return run_git(repo, "log", "-1", "--format=%B", commit)


def push_branch(repo, remote, branch):
    """Push one branch to the remote under the same name (never a force push).

    Example: push_branch(".", "origin", "promote/fix-to-qa")
    """
    run_git(repo, "push", remote, "refs/heads/%s:refs/heads/%s" % (branch, branch))
