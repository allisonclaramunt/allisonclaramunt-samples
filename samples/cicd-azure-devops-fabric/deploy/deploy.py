"""Release entry point: publish the Fabric items of this repository to one stage with fabric-cicd.

Usage (from the repository root, inside the release pipeline):
    python deploy/deploy.py --environment QA

What it does:
1. reads the target workspace and the item exclusions of the stage from deploy/environments.yml;
2. builds the service-principal credential from environment variables (filled from Key Vault);
3. publishes every item in scope; fabric-cicd applies deploy/parameter.yml for the stage;
4. removes items from the workspace that are no longer in git (orphans), except excluded ones.
"""

import argparse
import re
import sys
from pathlib import Path

from fabric_release_config import STAGES, load_stage_settings, service_principal_credential

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ITEMS_DIR = REPOSITORY_ROOT / "fabric"
ITEM_TYPES_IN_SCOPE = ["Notebook", "DataPipeline"]

# A pattern that matches no item name: item names are never empty.
# Never use "" here: an empty pattern matches every item, and on older fabric-cicd versions
# that silently turns off the orphan cleanup.
NOTHING_EXCLUDED = "^$"


def parse_arguments(argv):
    """Read the command line.

    Example: parse_arguments(["--environment", "QA"]).environment -> "QA"
    """
    parser = argparse.ArgumentParser(description="Publish the Fabric items to one stage.")
    parser.add_argument("--environment", required=True, choices=STAGES, help="Target stage: DEV, QA or PROD.")
    parser.add_argument("--repository", default=str(DEFAULT_ITEMS_DIR), help="Folder that holds the item folders.")
    return parser.parse_args(argv)


def exclusion_pattern(item_names):
    """Regex for fabric-cicd's item_name_exclude_regex.

    Example: exclusion_pattern([]) -> "^$"; exclusion_pattern(["nb_a", "pl_b"]) -> "^(nb_a|pl_b)$"
    """
    # Nothing to exclude: a pattern that matches nothing
    if not item_names:
        return NOTHING_EXCLUDED
    # Exact names only, so "nb_a" never excludes "nb_a_v2"
    escaped = [re.escape(name) for name in item_names]
    return "^(" + "|".join(escaped) + ")$"


def build_workspace_arguments(stage, stage_settings, repository_dir, credential):
    """Keyword arguments for fabric_cicd.FabricWorkspace.

    Example: build_workspace_arguments("QA", {"workspace_id": "w"}, "fabric", cred)
    -> {"workspace_id": "w", "environment": "QA", "repository_directory": "fabric", ...}
    """
    return {
        "workspace_id": stage_settings["workspace_id"],
        # The environment name selects the column of parameter.yml (DEV / QA / PROD)
        "environment": stage,
        "repository_directory": str(repository_dir),
        "item_type_in_scope": list(ITEM_TYPES_IN_SCOPE),
        "token_credential": credential,
    }


def publish(fabric_cicd, workspace_arguments, exclude_regex):
    """Publish all items, then remove orphans; both skip the excluded names.

    Example: publish(fabric_cicd, build_workspace_arguments(...), "^$") -> the FabricWorkspace object
    """
    # Step 1: the target workspace, with the stage values of parameter.yml
    workspace = fabric_cicd.FabricWorkspace(**workspace_arguments)
    # Step 2: create or update every item in scope
    fabric_cicd.publish_all_items(workspace, item_name_exclude_regex=exclude_regex)
    # Step 3: delete items that left git, but never an excluded one
    fabric_cicd.unpublish_all_orphan_items(workspace, item_name_exclude_regex=exclude_regex)
    return workspace


def main(argv=None):
    """Run one release. Returns 0 on success.

    Example: main(["--environment", "DEV"]) -> 0
    """
    args = parse_arguments(argv)
    # Step 1: stage settings and credential (fails early, before anything is published)
    stage_settings = load_stage_settings(args.environment)
    credential = service_principal_credential()
    # Step 2: fabric-cicd is imported here, so this module imports without it
    import fabric_cicd

    # Step 3: publish
    workspace_arguments = build_workspace_arguments(args.environment, stage_settings, args.repository, credential)
    exclude_regex = exclusion_pattern(stage_settings["exclude_items"])
    print("Release to %s (%s), excluded items: %s" % (
        args.environment, stage_settings.get("workspace_name", ""), stage_settings["exclude_items"] or "none"))
    publish(fabric_cicd, workspace_arguments, exclude_regex)
    return 0


if __name__ == "__main__":
    sys.exit(main())
