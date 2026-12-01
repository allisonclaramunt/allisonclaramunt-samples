"""CI check: every find_replace entry of parameter.yml has a value for DEV, QA and PROD.

Usage (from the repository root):
    python checks/check_parameter_coverage.py deploy/parameter.yml

A missing stage would make fabric-cicd leave the DEV value in place for that stage, silently.
Exit code 1 when any entry is incomplete.
"""

import sys

from fabric_repo import STAGES, read_parameter_file


def entry_problems(entry):
    """Problems of one entry, as readable messages.

    Example: entry_problems({"find_value": "x", "replace_value": {"DEV": "x", "QA": "y"}})
    -> ["find_value 'x' has no PROD value"]
    """
    problems = []
    find_value = entry.get("find_value", "")
    # Step 1: the entry must say what to find
    if not find_value:
        problems.append("an entry has an empty find_value")
    # Step 2: every stage needs a non-empty value
    for stage in STAGES:
        if not entry.get("replace_value", {}).get(stage):
            problems.append("find_value '%s' has no %s value" % (find_value, stage))
    return problems


def duplicate_find_values(entries):
    """find_values listed more than once (the second entry would never apply).

    Example: duplicate_find_values([{"find_value": "x"}, {"find_value": "x"}]) -> ["x"]
    """
    seen = set()
    duplicates = []
    for entry in entries:
        value = entry.get("find_value", "").lower()
        if value in seen and value not in duplicates:
            duplicates.append(value)
        seen.add(value)
    return duplicates


def coverage_problems(entries):
    """All problems of a parameter file's entries.

    Example: coverage_problems([]) -> ["parameter.yml has no find_replace entries"]
    """
    # Step 1: an empty file is a mistake, not a pass
    if not entries:
        return ["parameter.yml has no find_replace entries"]
    # Step 2: each entry on its own
    problems = []
    for entry in entries:
        problems.extend(entry_problems(entry))
    # Step 3: duplicates across entries
    for value in duplicate_find_values(entries):
        problems.append("find_value '%s' is listed more than once" % value)
    return problems


def main(argv=None):
    """Print the problems; return 1 when there is any."""
    if argv is None:
        argv = sys.argv[1:]
    problems = coverage_problems(read_parameter_file(argv[0]))
    for problem in problems:
        print("PARAMETER " + problem)
    print("Parameter coverage problems: %d" % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
