"""Pipeline schedules per stage: what a find_replace rule makes of a .schedules file, and whether Fabric accepts it.

The .schedules file of a pipeline is committed switched off. At release, two regex rules of parameter.yml
switch it on for the stages that should run it. This module applies those rules to the file text for one
stage, the way fabric-cicd applies a regex rule, so a test can prove the result before any release:

- a rule applies only to the files its filters name (item_type, item_name, file_path);
- with is_regex, only the text matched by the pattern's capture group is replaced, at every match;
- without is_regex, the find_value itself is replaced.

Then schedule_problems() checks what Fabric checks on import: `enabled` and `enabledControlType` must agree.
A file where they disagree breaks the git sync of the workspace.

Standard library only. Usage (from the repository root):
    python deploy/schedule_rules.py fabric/pl_daily_load.DataPipeline deploy/parameter.yml QA
"""

import fnmatch
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "checks"))

from fabric_repo import read_parameter_file, split_item_folder  # noqa: E402

SCHEDULES_FILE = ".schedules"
CONTROL_TYPE_FOR = {True: "UserEnabled", False: "UserDisabled"}


def is_true(text):
    """A YAML flag written as text.

    Example: is_true("true") -> True; is_true("") -> False
    """
    return str(text).strip().lower() == "true"


def rule_applies(entry, item_type, item_name, relative_path):
    """True when an entry's filters (all optional) let it touch this file.

    relative_path is the file's path inside the items folder, with forward slashes.
    Example: rule_applies({"item_name": "pl_daily_load", "file_path": "**/.schedules"},
                          "DataPipeline", "pl_daily_load", "pl_daily_load.DataPipeline/.schedules") -> True
    """
    # Step 1: the item type and the item name, when the entry names them
    if entry.get("item_type") and entry["item_type"] != item_type:
        return False
    if entry.get("item_name") and entry["item_name"] != item_name:
        return False
    # Step 2: the file path pattern ("*" also crosses folders here, enough for "**/.schedules")
    if entry.get("file_path") and not fnmatch.fnmatch(relative_path, entry["file_path"]):
        return False
    return True


def replace_capture_group(text, pattern, value):
    """Replace what the pattern's first capture group matched, at every match.

    Example: replace_capture_group('"enabled": false', r'"enabled":\\s*(true|false)', "true") -> '"enabled": true'
    """
    regex = re.compile(pattern)
    if regex.groups < 1:
        raise ValueError("a regex find_value needs one capture group: %s" % pattern)

    def swap(match):
        # Positions of the group inside the whole match: keep the text around it, swap the group
        group_start = match.start(1) - match.start(0)
        group_end = match.end(1) - match.start(0)
        whole = match.group(0)
        return whole[:group_start] + value + whole[group_end:]

    return regex.sub(swap, text)


def apply_entry(text, entry, stage):
    """The text after one entry, for one stage. An entry without a value for the stage changes nothing.

    Example: apply_entry("a-dev", {"find_value": "dev", "replace_value": {"QA": "qa"}}, "QA") -> "a-qa"
    """
    value = entry.get("replace_value", {}).get(stage)
    if value is None:
        return text
    if is_true(entry.get("is_regex", "")):
        return replace_capture_group(text, entry["find_value"], value)
    return text.replace(entry["find_value"], value)


def apply_find_replace(text, entries, stage, item_type, item_name, relative_path):
    """The file text as the release writes it to one stage: every applicable entry, in file order.

    Example: apply_find_replace(schedules_text, entries, "QA", "DataPipeline", "pl_daily_load",
                                "pl_daily_load.DataPipeline/.schedules") -> the text with "enabled": true
    """
    for entry in entries:
        if rule_applies(entry, item_type, item_name, relative_path):
            text = apply_entry(text, entry, stage)
    return text


def schedule_problems(text):
    """What Fabric would reject in a .schedules text, as readable messages.

    Each schedule needs a true/false `enabled`. When it also has `enabledControlType`, the two must agree:
    true goes with UserEnabled, false with UserDisabled. A missing enabledControlType is accepted.
    Example: schedule_problems('{"schedules": [{"enabled": false, "enabledControlType": "UserEnabled"}]}')
    -> ["schedule 1: 'enabled' is required to be true when 'enabledControlType' is 'UserEnabled'"]
    """
    problems = []
    for number, schedule in enumerate(json.loads(text).get("schedules", []), start=1):
        enabled = schedule.get("enabled")
        control = schedule.get("enabledControlType")
        # Step 1: enabled must be a real true or false
        if not isinstance(enabled, bool):
            problems.append("schedule %d: 'enabled' must be true or false, got %r" % (number, enabled))
            continue
        # Step 2: no control type is fine; a control type must match enabled
        if control is not None and control != CONTROL_TYPE_FOR[enabled]:
            needed = "true" if control == "UserEnabled" else "false"
            problems.append("schedule %d: 'enabled' is required to be %s when 'enabledControlType' is '%s'"
                            % (number, needed, control))
    return problems


def enabled_flags(text):
    """The `enabled` value of every schedule in a .schedules text.

    Example: enabled_flags('{"schedules": [{"enabled": true}]}') -> [True]
    """
    return [schedule.get("enabled") for schedule in json.loads(text).get("schedules", [])]


def released_schedules(item_folder, parameter_file, stage):
    """The .schedules text of one item folder as the release writes it to a stage.

    Example: released_schedules("fabric/pl_daily_load.DataPipeline", "deploy/parameter.yml", "QA")
    -> the file with "enabled": true and "enabledControlType": "UserEnabled"
    """
    folder = Path(item_folder)
    item_name, item_type = split_item_folder(folder.name)
    text = (folder / SCHEDULES_FILE).read_text(encoding="utf-8")
    relative_path = folder.name + "/" + SCHEDULES_FILE
    return apply_find_replace(text, read_parameter_file(parameter_file), stage, item_type, item_name, relative_path)


def main(argv=None):
    """Print the released schedule of one stage and its problems; return 1 when Fabric would reject it."""
    if argv is None:
        argv = sys.argv[1:]
    item_folder, parameter_file, stage = argv[0], argv[1], argv[2]
    text = released_schedules(item_folder, parameter_file, stage)
    problems = schedule_problems(text)
    print("%s in %s: enabled = %s" % (Path(item_folder).name, stage, enabled_flags(text)))
    for problem in problems:
        print("SCHEDULE " + problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
