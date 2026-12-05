"""CI check: item names follow the naming rules.

Usage (from the repository root):
    python checks/check_item_names.py fabric

Rules:
- the prefix matches the type: nb_ for Notebook, pl_ for DataPipeline, sm_ for SemanticModel;
- lower-case snake case: letters and digits in words joined by single underscores;
- the displayName in .platform equals the folder name, so the item-name exclusion list always hits.
Exit code 1 when any rule fails.
"""

import re
import sys

from fabric_repo import list_item_folders, read_platform, split_item_folder

PREFIX_BY_TYPE = {"Notebook": "nb_", "DataPipeline": "pl_", "SemanticModel": "sm_"}

# Words of lower-case letters and digits, joined by single underscores: nb_hello_gold
SNAKE_CASE = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)+$")


def name_problems(name, item_type):
    """Problems of one item name, as readable messages.

    Example: name_problems("nb_hello_gold", "Notebook") -> []
             name_problems("NB_Hello", "Notebook") -> ["'NB_Hello' is not lower-case snake case"]
    """
    problems = []
    # Step 1: only known item types
    prefix = PREFIX_BY_TYPE.get(item_type)
    if prefix is None:
        return ["'%s' has an unknown item type '%s'" % (name, item_type)]
    # Step 2: the prefix of the type
    if not name.startswith(prefix):
        problems.append("'%s' must start with '%s' (type %s)" % (name, prefix, item_type))
    # Step 3: lower-case snake case
    if not SNAKE_CASE.match(name):
        problems.append("'%s' is not lower-case snake case" % name)
    return problems


def is_valid_item_name(name, item_type):
    """True when the name passes every rule.

    Example: is_valid_item_name("pl_daily_load", "DataPipeline") -> True
    """
    return not name_problems(name, item_type)


def folder_problems(folder):
    """Problems of one item folder: its name, and its displayName against the folder name.

    Example: folder_problems(Path("fabric/nb_hello_gold.Notebook")) -> []
    """
    name, item_type = split_item_folder(folder.name)
    problems = name_problems(name, item_type)
    display_name = read_platform(folder)["metadata"]["displayName"]
    if display_name != name:
        problems.append("folder '%s' holds displayName '%s'" % (folder.name, display_name))
    return problems


def main(argv=None):
    """Print the problems; return 1 when there is any."""
    if argv is None:
        argv = sys.argv[1:]
    problems = []
    for folder in list_item_folders(argv[0]):
        problems.extend(folder_problems(folder))
    for problem in problems:
        print("NAME " + problem)
    print("Item name problems: %d" % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
