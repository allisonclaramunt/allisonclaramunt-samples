"""Shared helpers of the CI checks: item folders and the parameter file.

Standard library only: the checks run on a bare build agent before anything is installed.
"""

import json
from pathlib import Path

STAGES = ("DEV", "QA", "PROD")


def list_item_folders(items_dir):
    """Item folders of a Fabric git folder: '<name>.<Type>' directories, sorted.

    Example: list_item_folders("fabric") -> [Path("fabric/nb_hello_gold.Notebook"), Path("fabric/pl_daily_load.DataPipeline")]
    """
    folders = []
    for path in sorted(Path(items_dir).iterdir()):
        if path.is_dir() and "." in path.name:
            folders.append(path)
    return folders


def split_item_folder(folder_name):
    """Split '<name>.<Type>' into its name and type.

    Example: split_item_folder("nb_hello_gold.Notebook") -> ("nb_hello_gold", "Notebook")
    """
    name, _, item_type = folder_name.rpartition(".")
    return name, item_type


def read_platform(item_folder):
    """The parsed .platform file of an item folder.

    Example: read_platform(Path("fabric/nb_hello_gold.Notebook"))["metadata"]["displayName"] -> "nb_hello_gold"
    """
    return json.loads((Path(item_folder) / ".platform").read_text(encoding="utf-8"))


def unquote(text):
    """Strip one pair of surrounding quotes.

    Example: unquote('"abc"') -> 'abc'
    """
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        return text[1:-1]
    return text


def indent_of(line):
    """Number of leading spaces.

    Example: indent_of("    QA: x") -> 4
    """
    return len(line) - len(line.lstrip(" "))


def read_find_replace_entries(text):
    """Read the find_replace entries of a fabric-cicd parameter.yml.

    Only the YAML subset the file uses is read: a list of entries, each with a find_value,
    a replace_value block (one 'STAGE: value' per line) and optional one-line fields.
    Example: '- find_value: "x"\\n  replace_value:\\n    QA: "y"' -> [{"find_value": "x", "replace_value": {"QA": "y"}}]
    """
    entries = []
    entry = None
    replace_indent = None
    for line in text.splitlines():
        content = line.strip()
        # Step 1: skip blank lines and comments
        if not content or content.startswith("#"):
            continue
        # Step 2: a new entry starts with "- find_value:"
        if content.startswith("- find_value:"):
            entry = {"find_value": unquote(content.split(":", 1)[1]), "replace_value": {}}
            entries.append(entry)
            replace_indent = None
            continue
        if entry is None:
            continue
        # Step 3: lines deeper than "replace_value:" are its stage values
        if replace_indent is not None and indent_of(line) > replace_indent:
            stage, _, value = content.partition(":")
            entry["replace_value"][stage.strip()] = unquote(value)
            continue
        replace_indent = None
        # Step 4: "replace_value:" opens the stage block; any other key is a one-line field
        key, _, value = content.partition(":")
        if key.strip() == "replace_value":
            replace_indent = indent_of(line)
        else:
            entry[key.strip()] = unquote(value)
    return entries


def read_parameter_file(path):
    """find_replace entries of a parameter file on disk.

    Example: read_parameter_file("deploy/parameter.yml")[0]["find_value"] -> "00000000-0000-0000-0000-00000000a100"
    """
    return read_find_replace_entries(Path(path).read_text(encoding="utf-8"))
