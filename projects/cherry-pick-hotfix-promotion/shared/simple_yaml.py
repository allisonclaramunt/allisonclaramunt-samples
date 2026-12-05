"""Read the small YAML subset that the files of this project use, with the standard library only.

Supported (and nothing more):
    key: value                 a top-level setting (text, quoted text, true / false, or an inline list)
    BLOCK:                     a line without a value opens a block
      key: value               an indented line is a setting of the open block
    # comment                  full-line comments and blank lines are skipped

Why not PyYAML: the release agent and the tests then need no extra package, and the files stay
simple enough for a reviewer to read in a pull request.

Example:
    read_settings('change: fix\\nQA:\\n  items: [a, b]\\n')
    -> {"change": "fix", "QA": {"items": ["a", "b"]}}
"""

from pathlib import Path


class SettingsError(Exception):
    """A settings file breaks the supported subset."""


def unquote(text):
    """Strip one pair of surrounding quotes.

    Example: unquote('"abc"') -> 'abc'; unquote('abc') -> 'abc'
    """
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        return text[1:-1]
    return text


def strip_comment(raw):
    """Remove a trailing ' # comment' that is not inside quotes.

    Example: strip_comment('abc  # note') -> 'abc'; strip_comment('"a # b"') -> '"a # b"'
    """
    quote = None
    for position, char in enumerate(raw):
        if char in ("'", '"'):
            quote = None if quote == char else (quote or char)
        if char == "#" and quote is None and (position == 0 or raw[position - 1].isspace()):
            return raw[:position].rstrip()
    return raw.rstrip()


def split_list(inner):
    """Split the inside of an inline list on commas that are not inside quotes.

    Example: split_list('"a,b", c') -> ['"a,b"', 'c']
    """
    parts, current, quote = [], "", None
    for char in inner:
        if char in ("'", '"'):
            quote = None if quote == char else (quote or char)
        if char == "," and quote is None:
            parts.append(current)
            current = ""
            continue
        current += char
    parts.append(current)
    return [part.strip() for part in parts if part.strip()]


def parse_value(raw):
    """Turn a value into a string, a boolean or a list of strings.

    Example: parse_value('[a, "b"]') -> ['a', 'b']; parse_value('false') -> False; parse_value('"x"') -> 'x'
    """
    raw = strip_comment(raw).strip()
    # Inline list: [a, b]
    if raw.startswith("[") and raw.endswith("]"):
        return [unquote(part) for part in split_list(raw[1:-1])]
    # Booleans, unquoted only
    if raw in ("true", "false"):
        return raw == "true"
    return unquote(raw)


def read_settings(text):
    """Parse the text of a settings file into a dict (blocks become nested dicts).

    Example: read_settings('QA:\\n  workspace_folder: process\\n') -> {"QA": {"workspace_folder": "process"}}
    """
    settings = {}
    block = None
    for number, line in enumerate(text.splitlines(), start=1):
        content = line.strip()
        # Step 1: skip blank lines and comments
        if not content or content.startswith("#"):
            continue
        key, colon, value = content.partition(":")
        if not colon:
            raise SettingsError("line %d has no 'key: value': %s" % (number, content))
        key = key.strip()
        value = strip_comment(value).strip()
        # Step 2: an indented line belongs to the open block
        if line[0].isspace():
            if block is None:
                raise SettingsError("line %d is indented but no block is open" % number)
            settings[block][key] = parse_value(value)
            continue
        # Step 3: a top-level line is a setting, or opens a block when it has no value
        if value:
            settings[key] = parse_value(value)
            block = None
        else:
            settings[key] = {}
            block = key
    return settings


def read_settings_file(path):
    """Read and parse one settings file.

    Example: read_settings_file("release/release_scope.yml")["QA"]["workspace_folder"] -> "process"
    """
    return read_settings(Path(path).read_text(encoding="utf-8"))
