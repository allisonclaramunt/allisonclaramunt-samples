"""Make empty markdown lines in Fabric notebooks '# ' (with the space), which git sync requires.

Usage: python tools/fix_markdown_blank_lines.py <folder> [<folder> ...]
Only lines that are exactly '#' inside MARKDOWN blocks change; code cells are left alone.
"""

import sys
from pathlib import Path

MARKDOWN = "# MARKDOWN ********************"
OTHER = ("# CELL ********************", "# PARAMETERS CELL ********************", "# METADATA ********************")


def fix_text(text):
    """Return (new_text, number_of_lines_changed)."""
    out, changed, in_markdown = [], 0, False
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped == MARKDOWN:
            in_markdown = True
        elif stripped in OTHER:
            in_markdown = False
        elif in_markdown and line.rstrip("\r") == "#":
            line = "# " + ("\r" if line.endswith("\r") else "")
            changed += 1
        out.append(line)
    return "\n".join(out), changed


def main(folders):
    for folder in folders:
        for path in Path(folder).rglob("notebook-content.py"):
            text = path.read_text(encoding="utf-8")
            new_text, changed = fix_text(text)
            if changed:
                with open(str(path), "w", encoding="utf-8", newline="") as handle:
                    handle.write(new_text)
                print("%3d lines  %s" % (changed, path))


if __name__ == "__main__":
    main(sys.argv[1:])
