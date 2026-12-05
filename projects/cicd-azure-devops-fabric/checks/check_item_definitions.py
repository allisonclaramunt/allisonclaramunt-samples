"""CI check: every item definition parses, before any release tries to publish it.

Usage (from the repository root):
    python checks/check_item_definitions.py fabric

Checks per item folder:
- .platform is valid JSON with a type, a displayName and a logicalId;
- a Notebook has notebook-content.py starting with the Fabric header;
- a DataPipeline has pipeline-content.json that parses and holds a list of activities;
- no two items share a logicalId.
Exit code 1 when any check fails.
"""

import json
import sys

from fabric_repo import list_item_folders

NOTEBOOK_HEADER = "# Fabric notebook source"


def read_json(path):
    """(parsed JSON, None) or (None, error message).

    Example: read_json(Path("fabric/pl_daily_load.DataPipeline/pipeline-content.json")) -> ({...}, None)
    """
    if not path.is_file():
        return None, "%s is missing" % path.as_posix()
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except ValueError as error:
        return None, "%s is not valid JSON (%s)" % (path.as_posix(), error)


def platform_problems(folder):
    """(logicalId or None, problems) of an item's .platform file.

    Example: platform_problems(Path("fabric/nb_hello_gold.Notebook")) -> ("00000000-0000-0000-0000-000000007001", [])
    """
    platform, error = read_json(folder / ".platform")
    if error:
        return None, [error]
    problems = []
    metadata = platform.get("metadata", {})
    logical_id = platform.get("config", {}).get("logicalId")
    # Each required field, named in the message
    for field, value in (("metadata.type", metadata.get("type")),
                         ("metadata.displayName", metadata.get("displayName")),
                         ("config.logicalId", logical_id)):
        if not value:
            problems.append("%s/.platform has no %s" % (folder.as_posix(), field))
    return logical_id, problems


def notebook_problems(folder):
    """Problems of a Notebook's content file.

    Example: notebook_problems(Path("fabric/nb_hello_gold.Notebook")) -> []
    """
    content = folder / "notebook-content.py"
    if not content.is_file():
        return ["%s is missing" % content.as_posix()]
    first_line = content.read_text(encoding="utf-8").splitlines()[:1]
    if first_line != [NOTEBOOK_HEADER]:
        return ["%s does not start with '%s'" % (content.as_posix(), NOTEBOOK_HEADER)]
    return []


def pipeline_problems(folder):
    """Problems of a DataPipeline's content file.

    Example: pipeline_problems(Path("fabric/pl_daily_load.DataPipeline")) -> []
    """
    pipeline, error = read_json(folder / "pipeline-content.json")
    if error:
        return [error]
    activities = pipeline.get("properties", {}).get("activities")
    if not isinstance(activities, list):
        return ["%s has no properties.activities list" % (folder / "pipeline-content.json").as_posix()]
    return []


def content_problems(folder, item_type):
    """Problems of the item's content file, by item type.

    Example: content_problems(Path("fabric/nb_hello_gold.Notebook"), "Notebook") -> []
    """
    if item_type == "Notebook":
        return notebook_problems(folder)
    if item_type == "DataPipeline":
        return pipeline_problems(folder)
    return []


def definition_problems(items_dir):
    """All problems of all item folders, including logicalIds used twice.

    Example: definition_problems("fabric") -> []
    """
    problems = []
    owner_by_logical_id = {}
    for folder in list_item_folders(items_dir):
        # Step 1: the .platform file
        logical_id, found = platform_problems(folder)
        problems.extend(found)
        # Step 2: the content file of the type
        item_type = folder.name.rpartition(".")[2]
        problems.extend(content_problems(folder, item_type))
        # Step 3: a logicalId belongs to one item only
        if logical_id:
            key = logical_id.lower()
            if key in owner_by_logical_id:
                problems.append("logicalId %s is used by %s and %s" % (logical_id, owner_by_logical_id[key], folder.name))
            else:
                owner_by_logical_id[key] = folder.name
    return problems


def main(argv=None):
    """Print the problems; return 1 when there is any."""
    if argv is None:
        argv = sys.argv[1:]
    problems = definition_problems(argv[0])
    for problem in problems:
        print("DEFINITION " + problem)
    print("Item definition problems: %d" % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
