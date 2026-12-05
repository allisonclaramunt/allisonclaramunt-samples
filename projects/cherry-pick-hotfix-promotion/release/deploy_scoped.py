"""Scoped release: publish ONE workspace folder of the branch to one stage with fabric-cicd.

Usage (from the repository root, inside the release pipeline, after prerelease_check.py passed):
    python release/deploy_scoped.py --stage QA

What it does:
1. reads the stage's release scope (release/release_scope.yml) and stops if a release file is missing;
2. builds the service-principal credential from environment variables (filled from Key Vault);
3. turns on the fabric-cicd feature flags the filters need;
4. publishes the items of that one workspace folder; fabric-cicd applies its parameter.yml for the stage;
5. deletes orphans only when the scope says unpublish_orphans: true (a hotfix release never does).

The other workspace folders (orchestration with its schedules, semantic models) are not touched at all:
this script has no way to reach them.
"""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from release_scope import (  # noqa: E402
    feature_flags, load_scope, publish_arguments, unpublish_arguments, workspace_arguments, workspace_directory,
)

CREDENTIAL_VARIABLES = ("SP_TENANT_ID", "SP_APP_ID", "SP_APP_SECRET")


class ReleaseStopped(Exception):
    """The release stopped before publishing anything. The message never holds a secret value."""


def read_credential_variables(environ=None):
    """The service-principal values from environment variables; names the missing ones, never the values.

    Example: read_credential_variables({"SP_TENANT_ID": "t", "SP_APP_ID": "a", "SP_APP_SECRET": "s"}) -> ("t", "a", "s")
    """
    environ = os.environ if environ is None else environ
    missing = [name for name in CREDENTIAL_VARIABLES if not environ.get(name)]
    if missing:
        raise ReleaseStopped("missing environment variables: %s" % ", ".join(missing))
    return tuple(environ[name] for name in CREDENTIAL_VARIABLES)


def check_release_files(scope, repo_root):
    """Stop before publishing when a file the release needs is not on the branch.

    Example: check_release_files(scope, ".") -> None, or ReleaseStopped("... fabric/process/parameter.yml ...")
    """
    missing = [path for path in scope["required_release_files"] if not (Path(repo_root) / path).is_file()]
    if missing:
        raise ReleaseStopped("release files missing on this branch: %s" % ", ".join(missing))
    if not workspace_directory(scope, repo_root).is_dir():
        raise ReleaseStopped("workspace folder %s is not on this branch" % scope["workspace_folder"])


def publish_scoped(fabric_cicd, scope, repo_root, credential):
    """Feature flags, workspace, publish and (only if the scope says so) orphan clean-up.

    Example: publish_scoped(fabric_cicd, load_scope("QA"), ".", credential) -> the FabricWorkspace object
    """
    # Step 1: the folder and item filters are experimental features of fabric-cicd
    for flag in feature_flags(scope):
        fabric_cicd.append_feature_flag(flag)
    # Step 2: the target workspace of the one released folder, with the stage values of its parameter.yml
    workspace = fabric_cicd.FabricWorkspace(**workspace_arguments(scope, repo_root, credential))
    # Step 3: create or update the items that pass the filters
    fabric_cicd.publish_all_items(workspace, **publish_arguments(scope))
    # Step 4: delete items that left git, only when the scope asks for it
    unpublish = unpublish_arguments(scope)
    if unpublish is not None:
        fabric_cicd.unpublish_all_orphan_items(workspace, **unpublish)
    return workspace


def parse_arguments(argv):
    parser = argparse.ArgumentParser(description="Publish one workspace folder to one stage.")
    parser.add_argument("--stage", required=True, help="Stage block of release/release_scope.yml, e.g. QA.")
    parser.add_argument("--repo", default=".", help="Repository root (default: current folder).")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_arguments(argv)
    # Step 1: scope and release files (fails before anything is published)
    scope = load_scope(args.stage)
    check_release_files(scope, args.repo)
    # Step 2: credential, then the libraries (imported here, so the module imports without them)
    tenant_id, app_id, secret = read_credential_variables()
    from azure.identity import ClientSecretCredential
    import fabric_cicd

    credential = ClientSecretCredential(tenant_id, app_id, secret)
    print("Scoped release to %s: only workspace folder '%s'" % (args.stage, scope["workspace_folder"]))
    publish_scoped(fabric_cicd, scope, args.repo, credential)
    return 0


if __name__ == "__main__":
    sys.exit(main())
