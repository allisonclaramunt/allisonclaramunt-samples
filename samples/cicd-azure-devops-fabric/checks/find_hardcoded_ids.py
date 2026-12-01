"""CI check: no hard-coded ID in an item file unless the parameter file replaces it per stage.

Usage (from the repository root):
    python checks/find_hardcoded_ids.py fabric deploy/parameter.yml

An ID (GUID) in an item file is fine when it is
- a find_value of parameter.yml (it gets the QA or PROD value at release time), or
- the logicalId of an item of this repository (fabric-cicd swaps it for the deployed item's ID).
Anything else would reach QA and PROD still pointing at DEV. Exit code 1 when one is found.
"""

import re
import sys
from pathlib import Path

from fabric_repo import list_item_folders, read_parameter_file, read_platform

GUID = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")


def find_guids(text):
    """(line number, GUID in lower case) for every GUID in a text.

    Example: find_guids('a\\n"id": "00000000-0000-0000-0000-0000000000ff"') -> [(2, "00000000-0000-0000-0000-0000000000ff")]
    """
    found = []
    for number, line in enumerate(text.splitlines(), start=1):
        for match in GUID.finditer(line):
            found.append((number, match.group(0).lower()))
    return found


def allowed_ids(item_folders, parameter_entries):
    """IDs an item file may hold: parameterised find_values plus the items' own logicalIds.

    Example: allowed_ids([Path("fabric/nb_a.Notebook")], [{"find_value": "x"}]) -> {"x", "<logicalId of nb_a>"}
    """
    allowed = set()
    # Step 1: every find_value of the parameter file
    for entry in parameter_entries:
        allowed.add(entry["find_value"].lower())
    # Step 2: every logicalId of the repository's items
    for folder in item_folders:
        allowed.add(read_platform(folder)["config"]["logicalId"].lower())
    return allowed


def scan_items(items_dir, parameter_file):
    """Findings as (file, line number, GUID) for IDs not covered by the parameter file.

    Example: scan_items("fabric", "deploy/parameter.yml") -> [] when every ID is parameterised
    """
    folders = list_item_folders(items_dir)
    allowed = allowed_ids(folders, read_parameter_file(parameter_file))
    findings = []
    for folder in folders:
        # Every file of the item, sorted for a stable report
        for path in sorted(p for p in folder.rglob("*") if p.is_file()):
            text = path.read_text(encoding="utf-8")
            for number, guid in find_guids(text):
                if guid not in allowed:
                    findings.append((path, number, guid))
    return findings


def main(argv=None):
    """Print the findings; return 1 when there is any."""
    if argv is None:
        argv = sys.argv[1:]
    items_dir, parameter_file = argv[0], argv[1]
    findings = scan_items(items_dir, parameter_file)
    for path, number, guid in findings:
        print("HARD-CODED ID %s:%d %s (add it to parameter.yml or use a logicalId)" % (Path(path).as_posix(), number, guid))
    print("Hard-coded IDs found: %d" % len(findings))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
