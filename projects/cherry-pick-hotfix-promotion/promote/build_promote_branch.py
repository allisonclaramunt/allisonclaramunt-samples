"""Build a promote branch: start from the target stage's branch and cherry-pick only the listed hotfix commits.

Usage (from the repository root):
    python promote/build_promote_branch.py --request promote/hotfix_request.yml --target-branch qa
    python promote/build_promote_branch.py --change fix-material-cost --commits a1b2c3d \\
        --allow fabric/process/nb_transform_profitability.Notebook/ --target-branch qa --push origin

What it does, in order:
1. checks every listed commit BEFORE anything is created: it exists, it is on the source branch, it is not a
   merge commit, the target does not have it yet, and every file it touches is inside the allowed scope;
2. creates promote/<change>-to-<target> from the target branch (never from the development branch);
3. cherry-picks the commits with -x, oldest first, so each copy names its original commit;
4. checks the result: exactly the listed commits are new, and every changed file is inside the scope;
5. optionally pushes the branch and writes the pull request description.

If any check or cherry-pick fails, nothing is left behind: the cherry-pick is aborted, the new branch is
deleted and the original checkout is restored. The pull request and the merge stay with people.
"""

import argparse
import fnmatch
import sys
from collections import namedtuple
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))

import git_tools  # noqa: E402
from simple_yaml import read_settings_file  # noqa: E402

CHERRY_PICK_LINE = "(cherry picked from commit %s)"

Promotion = namedtuple("Promotion", "branch target_branch target_commit picks files")
Pick = namedtuple("Pick", "original copy subject")


class PromotionRefused(Exception):
    """The promotion was refused or rolled back; the message says why and lists every reason."""


# ---------------------------------------------------------------------------
# Scope: which paths a hotfix may touch
# ---------------------------------------------------------------------------

def path_in_scope(path, allowed_patterns):
    """True when a repository path matches one allowed pattern.

    A pattern ending in '/' is a folder (everything below it); any other pattern is an fnmatch pattern.
    Example: path_in_scope("fabric/process/nb_a.Notebook/notebook-content.py", ["fabric/process/nb_a.Notebook/"]) -> True
             path_in_scope("fabric/orchestrate/pl_a.DataPipeline/pipeline-content.json", ["fabric/process/"]) -> False
    """
    for pattern in allowed_patterns:
        if pattern.endswith("/") and path.startswith(pattern):
            return True
        if not pattern.endswith("/") and fnmatch.fnmatchcase(path, pattern):
            return True
    return False


def paths_outside_scope(paths, allowed_patterns):
    """The paths that match no allowed pattern.

    Example: paths_outside_scope(["a/x.py", "b/y.py"], ["a/"]) -> ["b/y.py"]
    """
    return [path for path in paths if not path_in_scope(path, allowed_patterns)]


def promote_branch_name(change, target_branch):
    """The name of the promote branch.

    Example: promote_branch_name("fix-material-cost", "qa") -> "promote/fix-material-cost-to-qa"
    """
    return "promote/%s-to-%s" % (change, target_branch)


# ---------------------------------------------------------------------------
# Step 1: check every commit before anything is created
# ---------------------------------------------------------------------------

def problems_of_commit(repo, commit, source_branch, target_branch, allowed_patterns, source_order):
    """Every reason why one commit may not be promoted (an empty list = it may).

    Example: problems_of_commit(".", "a1b2...", "dev", "qa", ["fabric/process/"], order) -> []
    """
    short = commit[:8]
    problems = []
    if commit not in source_order:
        problems.append("%s is not on the source branch '%s'" % (short, source_branch))
    if len(git_tools.parents_of(repo, commit)) > 1:
        problems.append("%s is a merge commit; list the commits it brought instead" % short)
        return problems
    if git_tools.is_ancestor(repo, commit, target_branch):
        problems.append("%s is already in '%s'" % (short, target_branch))
    elif git_tools.has_equivalent_change(repo, commit, target_branch):
        problems.append("%s: '%s' already holds the same change under another id" % (short, target_branch))
    outside = paths_outside_scope(git_tools.files_of_commit(repo, commit), allowed_patterns)
    for path in outside:
        problems.append("%s touches %s, outside the allowed scope" % (short, path))
    return problems


def check_request(repo, commits, source_branch, target_branch, allowed_patterns):
    """Resolve and check the listed commits; return their full ids, oldest first.

    Raises PromotionRefused with every problem at once, so one run shows the whole picture.
    Example: check_request(".", ["a1b2c3d"], "dev", "qa", ["fabric/process/"]) -> ["a1b2c3d4..."]
    """
    problems = []
    # The basics: a clean checkout, a scope, and both branches
    if not commits:
        problems.append("no commit listed")
    if not allowed_patterns:
        problems.append("no allowed scope given: list the folders or files the hotfix may touch")
    if git_tools.has_uncommitted_changes(repo):
        problems.append("the working tree has uncommitted changes")
    for branch in (source_branch, target_branch):
        if not git_tools.branch_exists(repo, branch):
            problems.append("branch '%s' does not exist locally" % branch)
    if problems:
        raise PromotionRefused("; ".join(problems))

    # Every commit, checked on its own
    source_order = git_tools.history_order(repo, source_branch)
    resolved = []
    for ref in commits:
        try:
            commit = git_tools.resolve_commit(repo, ref)
        except git_tools.GitError as error:
            problems.append(str(error))
            continue
        resolved.append(commit)
        problems.extend(problems_of_commit(repo, commit, source_branch, target_branch, allowed_patterns, source_order))
    if problems:
        raise PromotionRefused("; ".join(problems))
    # Oldest first, as on the source branch, so later fixes apply on top of earlier ones
    return sorted(set(resolved), key=lambda commit: source_order[commit])


# ---------------------------------------------------------------------------
# Steps 2 and 3: create the branch and cherry-pick
# ---------------------------------------------------------------------------

def roll_back(repo, original_ref, branch):
    """Abort a cherry-pick in progress, go back to the original checkout and delete the new branch."""
    git_tools.run_git(repo, "cherry-pick", "--abort", check=False)
    git_tools.switch_to(repo, original_ref)
    if git_tools.branch_exists(repo, branch):
        git_tools.run_git(repo, "branch", "-D", branch)


def cherry_pick_all(repo, commits):
    """Cherry-pick each commit with -x; return the Pick list. Raises PromotionRefused on a conflict."""
    picks = []
    for commit in commits:
        subject = git_tools.run_git(repo, "log", "-1", "--format=%s", commit)
        try:
            git_tools.run_git(repo, "cherry-pick", "-x", commit)
        except git_tools.GitError:
            files = git_tools.conflicting_files(repo)
            raise PromotionRefused("cherry-pick of %s stopped with a conflict in: %s. The target has changed "
                                   "these files since the hotfix was written; promote the commits it depends on "
                                   "or resolve it on the development branch first" % (commit[:8], ", ".join(files) or "?"))
        picks.append(Pick(commit, git_tools.run_git(repo, "rev-parse", "HEAD"), subject))
    return picks


# ---------------------------------------------------------------------------
# Step 4: check the result
# ---------------------------------------------------------------------------

def result_problems(repo, target_commit, branch, picks, allowed_patterns):
    """Every reason why the promote branch is not exactly the hotfix on top of the target (empty = fine)."""
    problems = []
    new_commits = git_tools.commits_between(repo, target_commit, branch)
    if new_commits != [pick.copy for pick in picks]:
        problems.append("the branch has %d new commits, expected %d" % (len(new_commits), len(picks)))
    for path in paths_outside_scope(git_tools.files_between(repo, target_commit, branch), allowed_patterns):
        problems.append("the branch changes %s, outside the allowed scope" % path)
    for pick in picks:
        if CHERRY_PICK_LINE % pick.original not in git_tools.commit_message(repo, pick.copy):
            problems.append("%s does not name its original commit" % pick.copy[:8])
    return problems


def build_promote_branch(repo, change, commits, source_branch, target_branch, allowed_patterns):
    """Run steps 1 to 4 and return a Promotion. On any failure nothing is left behind.

    Example: build_promote_branch(".", "fix-material-cost", ["a1b2c3d"], "dev", "qa", ["fabric/process/"])
    -> Promotion(branch="promote/fix-material-cost-to-qa", ...)
    """
    branch = promote_branch_name(change, target_branch)
    # Step 1: all checks first; nothing exists yet if they fail
    ordered = check_request(repo, commits, source_branch, target_branch, allowed_patterns)
    if git_tools.branch_exists(repo, branch):
        raise PromotionRefused("branch '%s' already exists; delete it or use another change name" % branch)

    original_ref = git_tools.current_ref(repo)
    target_commit = git_tools.resolve_commit(repo, target_branch)
    try:
        # Step 2: the promote branch starts from the target, never from the development branch
        git_tools.run_git(repo, "switch", "-c", branch, target_commit)
        # Step 3: copy only the hotfix commits
        picks = cherry_pick_all(repo, ordered)
        # Step 4: the branch must be exactly the hotfix on top of the target
        problems = result_problems(repo, target_commit, branch, picks, allowed_patterns)
        if problems:
            raise PromotionRefused("; ".join(problems))
    except Exception:
        roll_back(repo, original_ref, branch)
        raise
    files = git_tools.files_between(repo, target_commit, branch)
    git_tools.switch_to(repo, original_ref)
    return Promotion(branch, target_branch, target_commit, picks, files)


# ---------------------------------------------------------------------------
# Step 5: the pull request description
# ---------------------------------------------------------------------------

def pull_request_description(promotion, change, stage):
    """Markdown for the pull request: what is promoted, from where, and what the reviewer checks.

    Example: pull_request_description(promotion, "fix-material-cost", "QA").startswith("## Hotfix") -> True
    """
    lines = [
        "## Hotfix promotion: %s" % change,
        "",
        "- Target stage: `%s`, target branch: `%s` (at `%s`)" % (stage, promotion.target_branch, promotion.target_commit[:8]),
        "- Promote branch: `%s`" % promotion.branch,
        "- Merge type: a normal merge, not squash, so every `cherry picked from commit` line stays",
        "",
        "| Original commit | Copy on this branch | Subject |",
        "|---|---|---|",
    ]
    lines += ["| `%s` | `%s` | %s |" % (p.original[:8], p.copy[:8], p.subject) for p in promotion.picks]
    lines += ["", "**Files changed (%d):**" % len(promotion.files), ""]
    lines += ["- `%s`" % path for path in promotion.files]
    lines += [
        "",
        "## For the reviewer",
        "",
        "- [ ] Every file above belongs to the hotfix, and nothing else is in the diff",
        "- [ ] The release scope of this stage covers the workspace of these files, and only that one",
        "- [ ] The pre-release check of the pipeline run is green",
    ]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def parse_arguments(argv):
    """Read the command line; flags override the request file."""
    parser = argparse.ArgumentParser(description="Build a promote branch with only the listed hotfix commits.")
    parser.add_argument("--repo", default=".", help="Repository folder (default: current folder).")
    parser.add_argument("--request", help="Hotfix request file (change, source_branch, commits, allowed_paths).")
    parser.add_argument("--change", help="Short name of the change, used in the branch name.")
    parser.add_argument("--commits", help="Commit ids, separated by spaces or commas.")
    parser.add_argument("--allow", action="append", help="An allowed folder (ending in /) or file pattern; repeatable.")
    parser.add_argument("--source-branch", help="Branch the hotfix commits come from (default: dev).")
    parser.add_argument("--target-branch", required=True, help="Branch of the target stage, e.g. qa or prod.")
    parser.add_argument("--stage", help="Stage name for the pull request text (default: target branch in capitals).")
    parser.add_argument("--push", metavar="REMOTE", help="Push the promote branch to this remote.")
    parser.add_argument("--pr-description", metavar="FILE", help="Write the pull request description here.")
    return parser.parse_args(argv)


def request_values(args):
    """Merge the request file and the flags into one dict."""
    request = read_settings_file(args.request) if args.request else {}
    commits = args.commits.replace(",", " ").split() if args.commits else request.get("commits", [])
    return {
        "change": args.change or request.get("change"),
        "commits": commits,
        "allowed": args.allow or request.get("allowed_paths", []),
        "source_branch": args.source_branch or request.get("source_branch", "dev"),
    }


def main(argv=None):
    args = parse_arguments(argv)
    values = request_values(args)
    if not values["change"]:
        print("REFUSED: no change name (--change or 'change:' in the request file)")
        return 2
    try:
        promotion = build_promote_branch(args.repo, values["change"], values["commits"], values["source_branch"],
                                         args.target_branch, values["allowed"])
    except (PromotionRefused, git_tools.GitError) as error:
        print("REFUSED: %s" % error)
        return 1
    print("Built %s from %s (%s)" % (promotion.branch, promotion.target_branch, promotion.target_commit[:8]))
    for pick in promotion.picks:
        print("  %s -> %s  %s" % (pick.original[:8], pick.copy[:8], pick.subject))
    print("Files changed: %d" % len(promotion.files))
    if args.pr_description:
        text = pull_request_description(promotion, values["change"], args.stage or args.target_branch.upper())
        Path(args.pr_description).write_text(text, encoding="utf-8")
    if args.push:
        git_tools.push_branch(args.repo, args.push, promotion.branch)
        print("Pushed %s to %s" % (promotion.branch, args.push))
    return 0


if __name__ == "__main__":
    sys.exit(main())
