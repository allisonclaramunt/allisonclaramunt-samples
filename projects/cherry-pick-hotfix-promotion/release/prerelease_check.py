"""Pre-release check: list what a scoped release WOULD publish or delete, and fail before anything is published.

Usage (from the repository root, on the branch that will be released):
    python release/prerelease_check.py --stage QA
    python release/prerelease_check.py --stage QA --changed-from HEAD^1 --target-inventory qa_items.json
    python release/prerelease_check.py --stage PROD --ref origin/prod        # only: are the release files there?

It applies the same filters fabric-cicd applies (item types, items_to_include, item name and folder
patterns) to the item folders of the released workspace folder, prints the list, and fails when:
1. an item of an in-development folder would be published. This is tested by the item's path,
   independently of the folder pattern, so a pattern that matches nothing is caught here and not in the
   target workspace;
2. the hotfix changes a file the release would not carry (another workspace folder, or an item the
   filters leave out), so the release would be green and the fix would still be missing;
3. items_to_include names an item that does not exist;
4. the release would delete items from the target workspace (orphan clean-up on, items not in git);
5. a file the release itself needs is missing on the branch.

Exit code 0 = safe to release; 1 = at least one FAIL; 2 = the scope file itself is wrong.
"""

import argparse
import json
import re
import sys
from collections import namedtuple
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import git_tools  # noqa: E402
from release_scope import ScopeError, load_scope, workspace_directory  # noqa: E402

ITEM_SUFFIXES = (".Notebook", ".DataPipeline", ".SemanticModel", ".Report", ".Lakehouse", ".Environment")

Item = namedtuple("Item", "name type folder_path rel_dir")
CheckResult = namedtuple("CheckResult", "publish left_out changed would_delete failures notes")


# ---------------------------------------------------------------------------
# Items in git
# ---------------------------------------------------------------------------

def read_platform(item_dir):
    """(type, displayName) from an item's .platform file.

    Example: read_platform(Path("fabric/process/nb_a.Notebook")) -> ("Notebook", "nb_a")
    """
    metadata = json.loads((item_dir / ".platform").read_text(encoding="utf-8"))["metadata"]
    return metadata["type"], metadata["displayName"]


def folder_path_of(item_dir, workspace_dir):
    """The item's folder path as fabric-cicd matches it: a leading slash, '' for the workspace root.

    Example: folder_path_of(Path("fabric/process/InDevelopment/nb_a.Notebook"), Path("fabric/process")) -> "/InDevelopment"
    """
    parent = item_dir.parent.relative_to(workspace_dir).as_posix()
    return "" if parent == "." else "/" + parent


def find_items(workspace_dir, repo_root):
    """Every item folder under one workspace folder, sorted by path.

    Example: find_items(Path("fabric/process"), Path("."))[0].name -> "nb_load_silver_sales"
    """
    items = []
    for folder in sorted(Path(workspace_dir).rglob("*")):
        if folder.is_dir() and folder.suffix in ITEM_SUFFIXES and (folder / ".platform").is_file():
            item_type, name = read_platform(folder)
            rel_dir = folder.relative_to(repo_root).as_posix()
            items.append(Item(name, item_type, folder_path_of(folder, Path(workspace_dir)), rel_dir))
    return items


# ---------------------------------------------------------------------------
# The filters of the release (the same order fabric-cicd applies them)
# ---------------------------------------------------------------------------

def reason_left_out(item, scope):
    """Why the release leaves this item out, or None when it would publish it.

    Example: reason_left_out(Item("nb_a", "Notebook", "/InDevelopment", "..."), scope) -> "folder excluded by ..."
    """
    if item.type not in scope["item_types_in_scope"]:
        return "type %s not in scope" % item.type
    if scope["items_to_include"] and "%s.%s" % (item.name, item.type) not in scope["items_to_include"]:
        return "not in items_to_include"
    if re.search(scope["item_exclude_regex"], item.name):
        return "name excluded by %s" % scope["item_exclude_regex"]
    if item.folder_path and re.search(scope["folder_exclude_regex"], item.folder_path):
        return "folder %s excluded by %s" % (item.folder_path, scope["folder_exclude_regex"])
    return None


def split_by_filters(items, scope):
    """(items it would publish, [(item, reason)] it leaves out).

    Example: split_by_filters(items, scope) -> ([Item(...), ...], [(Item(...), "folder ... excluded ...")])
    """
    publish, left_out = [], []
    for item in items:
        reason = reason_left_out(item, scope)
        if reason is None:
            publish.append(item)
        else:
            left_out.append((item, reason))
    return publish, left_out


def is_in_development(item, in_development_folders):
    """True when any folder above the item is an in-development folder (by path, not by pattern).

    Example: is_in_development(Item("nb_a", "Notebook", "/InDevelopment/anna", "..."), ["InDevelopment"]) -> True
    """
    parts = [part for part in item.folder_path.split("/") if part]
    return any(part in in_development_folders for part in parts)


# ---------------------------------------------------------------------------
# The hotfix files, the target workspace, the release files
# ---------------------------------------------------------------------------

def item_of_path(path, items):
    """The item a repository path belongs to, or None.

    Example: item_of_path("fabric/process/nb_a.Notebook/notebook-content.py", items) -> Item("nb_a", ...)
    """
    for item in items:
        if path.startswith(item.rel_dir + "/"):
            return item
    return None


def changed_file_failures(changed_paths, scope, all_items, publish):
    """FAIL lines for changed files the release would not carry, and the set of changed items it does carry.

    Example: changed_file_failures(["fabric/orchestrate/pl_a.DataPipeline/pipeline-content.json"], scope, items, publish)
    -> (["the hotfix changes fabric/orchestrate/... but the release only publishes fabric/process"], set())
    """
    released_prefix = "%s/%s/" % (scope["items_root"], scope["workspace_folder"])
    failures, changed = [], set()
    published_dirs = {item.rel_dir for item in publish}
    for path in changed_paths:
        # Release scripts, docs, tests: not Fabric items, nothing to publish
        if not path.startswith(scope["items_root"] + "/"):
            continue
        if not path.startswith(released_prefix):
            failures.append("the hotfix changes %s but the release only publishes %s"
                            % (path, released_prefix.rstrip("/")))
            continue
        item = item_of_path(path, all_items)
        if item is None:
            continue  # parameter.yml or another file of the workspace folder: carried by the release itself
        if item.rel_dir in published_dirs:
            changed.add(item.rel_dir)
        else:
            failures.append("the hotfix changes %s.%s but the release filters leave it out" % (item.name, item.type))
    return failures, changed


def orphans(inventory, all_items, scope):
    """Items in the target workspace that are not in git: the orphan clean-up would delete them.

    inventory = [{"name": "nb_a", "type": "Notebook"}, ...], e.g. exported from the workspace before the release.
    Example: orphans([{"name": "nb_manual", "type": "Notebook"}], items, scope) -> ["nb_manual.Notebook"]
    """
    in_git = {(item.name, item.type) for item in all_items}
    found = []
    for entry in inventory:
        key = (entry["name"], entry["type"])
        if entry["type"] not in scope["item_types_in_scope"] or key in in_git:
            continue
        if re.search(scope["item_exclude_regex"], entry["name"]):
            continue
        found.append("%s.%s" % key)
    return sorted(found)


def missing_release_files(repo_root, required, ref=None):
    """Required release files that are not there: in the working tree, or on a git ref when given.

    Example: missing_release_files(".", ["release/deploy_scoped.py"]) -> []
             missing_release_files(".", ["release/deploy_scoped.py"], ref="origin/prod") -> ["release/deploy_scoped.py"]
    """
    if ref:
        return [path for path in required if not git_tools.git_succeeds(repo_root, "cat-file", "-e", "%s:%s" % (ref, path))]
    return [path for path in required if not (Path(repo_root) / path).is_file()]


# ---------------------------------------------------------------------------
# The whole check
# ---------------------------------------------------------------------------

def evaluate(scope, repo_root, changed_paths=None, inventory=None, ref=None):
    """Run every rule and return a CheckResult (failures empty = safe to release).

    Example: evaluate(load_scope("QA"), ".").failures -> []
    """
    failures, notes = [], []
    # Rule 5 first: without its own files the release cannot run at all
    for path in missing_release_files(repo_root, scope["required_release_files"], ref):
        failures.append("release file %s is missing%s" % (path, " on " + ref if ref else ""))

    workspace_dir = workspace_directory(scope, repo_root)
    if not workspace_dir.is_dir():
        failures.append("workspace folder %s does not exist" % workspace_dir.as_posix())
        return CheckResult([], [], set(), [], failures, notes)

    all_items = find_items(workspace_dir, Path(repo_root))
    publish, left_out = split_by_filters(all_items, scope)

    # Rule 1: never an in-development item, whatever the folder pattern says
    for item in publish:
        if is_in_development(item, scope["in_development_folders"]):
            failures.append("in-development item %s.%s (folder %s) would be published: folder_exclude_regex %s "
                            "does not match it" % (item.name, item.type, item.folder_path, scope["folder_exclude_regex"]))

    # Rule 3: every named item exists
    names = {"%s.%s" % (item.name, item.type) for item in all_items}
    for wanted in scope["items_to_include"]:
        if wanted not in names:
            failures.append("items_to_include names %s, which is not in %s" % (wanted, workspace_dir.as_posix()))

    # Rule 2: the hotfix travels with this release
    changed = set()
    if changed_paths is not None:
        changed_failures, changed = changed_file_failures(changed_paths, scope, all_items, publish)
        failures.extend(changed_failures)
        if not changed and not changed_failures:
            notes.append("no Fabric item changed since the given commit")

    # Rule 4: nothing is deleted from the target workspace
    would_delete = []
    if inventory is not None:
        found = orphans(inventory, all_items, scope)
        if scope["unpublish_orphans"]:
            would_delete = found
            failures.extend("the release would delete %s from the target workspace" % name for name in found)
        elif found:
            notes.append("not in git, kept because unpublish_orphans is false: %s" % ", ".join(found))
    elif scope["unpublish_orphans"]:
        notes.append("unpublish_orphans is true but no target inventory was given: deletions not listed")
    return CheckResult(publish, left_out, changed, would_delete, failures, notes)


def report_lines(scope, result):
    """The printed report: what would be published, left out and deleted, then the verdict."""
    lines = ["Release scope %s: workspace folder '%s' -> workspace %s"
             % (scope["stage"], scope["workspace_folder"], scope["workspace_id"]), ""]
    lines.append("WOULD PUBLISH (%d):" % len(result.publish))
    for item in result.publish:
        mark = "changed by the hotfix" if item.rel_dir in result.changed else "republished, same content"
        lines.append("  %-40s %s" % ("%s.%s" % (item.name, item.type), mark))
    lines.append("LEFT OUT (%d):" % len(result.left_out))
    lines.extend("  %-40s %s" % ("%s.%s" % (item.name, item.type), reason) for item, reason in result.left_out)
    lines.append("WOULD DELETE (%d):" % len(result.would_delete))
    lines.extend("  " + name for name in result.would_delete)
    lines.extend("NOTE  " + note for note in result.notes)
    lines.extend("FAIL  " + failure for failure in result.failures)
    lines.append("")
    lines.append("%d FAIL" % len(result.failures))
    return lines


def parse_arguments(argv):
    parser = argparse.ArgumentParser(description="List what a scoped release would publish, and fail if unsafe.")
    parser.add_argument("--stage", required=True, help="Stage block of the scope file, e.g. QA or PROD.")
    parser.add_argument("--scope", help="Release scope file (default: release/release_scope.yml).")
    parser.add_argument("--repo", default=".", help="Repository root (default: current folder).")
    parser.add_argument("--changed-from", metavar="REF", help="Compare with this commit to find the hotfix files.")
    parser.add_argument("--target-inventory", metavar="JSON", help="Items now in the target workspace (name, type).")
    parser.add_argument("--ref", help="Check the required release files on this git ref instead of the working tree.")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_arguments(argv)
    try:
        scope = load_scope(args.stage, args.scope) if args.scope else load_scope(args.stage)
    except ScopeError as error:
        print("SCOPE ERROR  %s" % error)
        return 2
    changed = git_tools.files_between(args.repo, args.changed_from, "HEAD") if args.changed_from else None
    inventory = json.loads(Path(args.target_inventory).read_text(encoding="utf-8")) if args.target_inventory else None
    result = evaluate(scope, args.repo, changed, inventory, args.ref)
    print("\n".join(report_lines(scope, result)))
    return 1 if result.failures else 0


if __name__ == "__main__":
    sys.exit(main())
