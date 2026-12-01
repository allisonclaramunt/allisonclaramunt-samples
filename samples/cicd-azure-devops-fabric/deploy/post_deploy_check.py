"""Post-deployment check: every item of the release exists in the target workspace.

Usage (from the repository root, right after deploy.py):
    python deploy/post_deploy_check.py --environment QA

It lists the items of the stage's workspace through the Fabric REST API and compares them with the
item folders in git (minus the excluded names). Exit code 1 when an item is missing.
"""

import argparse
import json
import sys
import urllib.request
from pathlib import Path

from fabric_release_config import STAGES, load_stage_settings, service_principal_credential

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ITEMS_DIR = REPOSITORY_ROOT / "fabric"
FABRIC_API = "https://api.fabric.microsoft.com/v1"
FABRIC_SCOPE = "https://api.fabric.microsoft.com/.default"


def read_repo_items(items_dir):
    """(type, name) of every item folder, read from its .platform file.

    Example: read_repo_items("fabric") -> {("DataPipeline", "pl_daily_load"), ("Notebook", "nb_hello_gold")}
    """
    items = set()
    for platform_file in sorted(Path(items_dir).glob("*/.platform")):
        metadata = json.loads(platform_file.read_text(encoding="utf-8"))["metadata"]
        items.add((metadata["type"], metadata["displayName"]))
    return items


def expected_items(repo_items, exclude_names):
    """The items the release must have created: repository items minus excluded names.

    Example: expected_items({("Notebook", "nb_a"), ("Notebook", "nb_b")}, ["nb_b"]) -> {("Notebook", "nb_a")}
    """
    return {item for item in repo_items if item[1] not in exclude_names}


def missing_items(expected, deployed):
    """Expected items not found in the workspace, sorted for a stable log.

    Example: missing_items({("Notebook", "nb_a")}, set()) -> [("Notebook", "nb_a")]
    """
    return sorted(expected - set(deployed))


def fetch_workspace_items(workspace_id, token, opener=urllib.request.urlopen):
    """(type, name) of every item in a workspace, following the API's continuation pages.

    Example: fetch_workspace_items("<workspace-id>", "<token>") -> {("Notebook", "nb_hello_gold"), ...}
    """
    items = set()
    url = "%s/workspaces/%s/items" % (FABRIC_API, workspace_id)
    while url:
        # Step 1: one page of items
        request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
        with opener(request) as response:
            page = json.loads(response.read().decode("utf-8"))
        # Step 2: keep type and name
        for item in page.get("value", []):
            items.add((item["type"], item["displayName"]))
        # Step 3: the next page, if any
        url = page.get("continuationUri")
    return items


def parse_arguments(argv):
    """Read the command line.

    Example: parse_arguments(["--environment", "PROD"]).environment -> "PROD"
    """
    parser = argparse.ArgumentParser(description="Check that every released item exists in the stage.")
    parser.add_argument("--environment", required=True, choices=STAGES)
    parser.add_argument("--repository", default=str(DEFAULT_ITEMS_DIR))
    return parser.parse_args(argv)


def main(argv=None):
    """Return 0 when every expected item exists, 1 otherwise."""
    args = parse_arguments(argv)
    # Step 1: what git says the stage must hold
    stage_settings = load_stage_settings(args.environment)
    expected = expected_items(read_repo_items(args.repository), stage_settings["exclude_items"])
    # Step 2: what the workspace holds, read as the release service principal
    token = service_principal_credential().get_token(FABRIC_SCOPE).token
    deployed = fetch_workspace_items(stage_settings["workspace_id"], token)
    # Step 3: report
    missing = missing_items(expected, deployed)
    for item_type, name in missing:
        print("MISSING in %s: %s (%s)" % (args.environment, name, item_type))
    print("Items expected: %d, missing: %d" % (len(expected), len(missing)))
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
