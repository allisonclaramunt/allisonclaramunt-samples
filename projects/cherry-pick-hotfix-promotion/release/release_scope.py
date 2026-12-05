"""Read the release scope of one stage and turn it into fabric-cicd arguments.

Shared by deploy_scoped.py (the release) and prerelease_check.py (the dry list before it), so both read
exactly the same filters.

Example:
    scope = load_scope("QA")
    scope["workspace_folder"]                     -> "process"
    publish_arguments(scope)["folder_path_exclude_regex"] -> "^/InDevelopment(?:/|$)"
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))

from simple_yaml import read_settings_file  # noqa: E402

DEFAULT_SCOPE_FILE = Path(__file__).resolve().parent / "release_scope.yml"
REQUIRED_KEYS = ("target_branch", "workspace_folder", "workspace_id", "environment", "item_types_in_scope",
                 "folder_exclude_regex", "item_exclude_regex")
LIST_KEYS = ("item_types_in_scope", "items_to_include", "in_development_folders", "required_release_files")
NOTHING_EXCLUDED = "^$"


class ScopeError(Exception):
    """The release scope is missing a value or holds a value that would make the release unsafe."""


def check_pattern(name, pattern):
    """A filter pattern must compile and must not be empty (an empty pattern matches every name).

    Example: check_pattern("item_exclude_regex", "^$") -> None; check_pattern("x", "") raises ScopeError
    """
    if pattern == "":
        raise ScopeError("%s is empty; use %s for 'nothing excluded'" % (name, NOTHING_EXCLUDED))
    try:
        re.compile(pattern)
    except re.error as error:
        raise ScopeError("%s is not a valid regular expression: %s" % (name, error))


def normalise_scope(stage, raw, items_root):
    """Fill defaults, check types and patterns; return the stage scope as a dict.

    Example: normalise_scope("QA", {...}, "fabric")["unpublish_orphans"] -> False
    """
    # An empty pattern is not "missing": check_pattern below refuses it with a clearer message
    patterns = ("folder_exclude_regex", "item_exclude_regex")
    missing = [key for key in REQUIRED_KEYS
               if raw.get(key) is None or (raw.get(key) in ("", []) and key not in patterns)]
    if missing:
        raise ScopeError("stage %s: missing %s" % (stage, ", ".join(missing)))
    scope = dict(raw)
    scope["stage"] = stage
    scope["items_root"] = items_root
    # Lists stay lists, even when written as one value
    for key in LIST_KEYS:
        value = scope.get(key, [])
        scope[key] = value if isinstance(value, list) else [value]
    # A hotfix release never deletes unless the file says so explicitly
    scope["unpublish_orphans"] = scope.get("unpublish_orphans", False) is True
    check_pattern("folder_exclude_regex", scope["folder_exclude_regex"])
    check_pattern("item_exclude_regex", scope["item_exclude_regex"])
    return scope


def load_scope(stage, scope_file=DEFAULT_SCOPE_FILE):
    """The checked scope of one stage.

    Example: load_scope("PROD")["target_branch"] -> "prod"
    """
    settings = read_settings_file(scope_file)
    if not isinstance(settings.get(stage), dict):
        raise ScopeError("stage %s is not in %s" % (stage, scope_file))
    return normalise_scope(stage, settings[stage], settings.get("items_root", "fabric"))


def workspace_directory(scope, repo_root):
    """The folder fabric-cicd publishes from (its repository_directory).

    Example: workspace_directory(scope, "C:/repo") -> Path("C:/repo/fabric/process")
    """
    return Path(repo_root) / scope["items_root"] / scope["workspace_folder"]


def workspace_arguments(scope, repo_root, credential):
    """Keyword arguments of fabric_cicd.FabricWorkspace.

    Example: workspace_arguments(scope, ".", cred)["item_type_in_scope"] -> ["Notebook", "DataPipeline"]
    """
    return {
        "workspace_id": scope["workspace_id"],
        "environment": scope["environment"],
        "repository_directory": str(workspace_directory(scope, repo_root)),
        "item_type_in_scope": list(scope["item_types_in_scope"]),
        "token_credential": credential,
    }


def publish_arguments(scope):
    """Keyword arguments of fabric_cicd.publish_all_items (besides the workspace).

    items_to_include is passed only when the scope names items; otherwise every item that passes the filters goes.
    Example: publish_arguments(scope) -> {"item_name_exclude_regex": "^$", "folder_path_exclude_regex": "^/InDevelopment(?:/|$)"}
    """
    arguments = {
        "item_name_exclude_regex": scope["item_exclude_regex"],
        "folder_path_exclude_regex": scope["folder_exclude_regex"],
    }
    if scope["items_to_include"]:
        arguments["items_to_include"] = list(scope["items_to_include"])
    return arguments


def unpublish_arguments(scope):
    """Keyword arguments of fabric_cicd.unpublish_all_orphan_items, or None when the scope does not delete.

    Example: unpublish_arguments({"unpublish_orphans": False, ...}) -> None
    """
    if not scope["unpublish_orphans"]:
        return None
    arguments = {"item_name_exclude_regex": scope["item_exclude_regex"]}
    if scope["items_to_include"]:
        arguments["items_to_include"] = list(scope["items_to_include"])
    return arguments


def feature_flags(scope):
    """fabric-cicd feature flags the scope needs (the folder and item filters are experimental features).

    Example: feature_flags(scope) -> ["enable_experimental_features", "enable_exclude_folder"]
    """
    flags = ["enable_experimental_features", "enable_exclude_folder"]
    if scope["items_to_include"]:
        flags.append("enable_items_to_include")
    return flags


def main(argv=None):
    """Print one value of a stage's scope, for pipeline steps.

    Example: python release/release_scope.py QA workspace_id -> 00000000-0000-0000-0000-0000000022b1
    """
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print("usage: release_scope.py <stage> <key>")
        return 2
    try:
        value = load_scope(argv[0])[argv[1]]
    except (ScopeError, KeyError) as error:
        print("SCOPE ERROR  %s" % error)
        return 2
    print(value if not isinstance(value, list) else " ".join(value))
    return 0


if __name__ == "__main__":
    sys.exit(main())
