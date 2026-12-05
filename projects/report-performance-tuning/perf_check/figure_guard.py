"""The figure guard: a faster measure counts only when it returns the same rows and the same figures.

Input: two CSV files with the rows a visual returns, before and after the change. Get them by running the real
query of the visual (saved from the Performance Analyzer export) against the old and the new measures, or with
"Export data" on the visual. One or more key columns identify a row; every other column is a figure.

Rules:
- the same columns on both sides;
- the same keys on both sides (no row lost, no row added) and no key twice;
- numbers equal within a small tolerance (rounding of the export);
- a blank is only equal to a blank: blank against 0 is a difference (in DAX a blank and a 0 behave differently).

Example:
    check = compare_result_rows(read_result_rows("before.csv"), read_result_rows("after.csv"), ["material", "plant"])
    check.equal   -> True or False
"""

import csv
from collections import namedtuple
from pathlib import Path

FigureCheck = namedtuple("FigureCheck", "equal rows_before rows_after problems")


def read_result_rows(path):
    """A result CSV as a list of dicts of text. Blank cells stay blank strings."""
    with open(Path(path), newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def parse_number(text):
    """A cell as a float, or None when it is not a number.

    Example: parse_number("1,250.50") -> 1250.5; parse_number("") -> None; parse_number("PL01") -> None
    """
    cleaned = str(text).strip().replace(",", "")
    if cleaned == "":
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def same_value(before, after, tolerance):
    """True when two cells hold the same figure.

    Example: same_value("10.001", "10.0", 0.005) -> True; same_value("", "0", 0.005) -> False
    """
    before_blank = str(before).strip() == ""
    after_blank = str(after).strip() == ""
    if before_blank or after_blank:
        return before_blank and after_blank
    before_number = parse_number(before)
    after_number = parse_number(after)
    if before_number is not None and after_number is not None:
        return abs(before_number - after_number) <= tolerance
    return str(before).strip() == str(after).strip()


def rows_by_key(rows, key_columns, side, problems):
    """{key tuple: row}; a key seen twice is a problem (the rows could not be matched one to one)."""
    keyed = {}
    for row in rows:
        key = tuple(row[column] for column in key_columns)
        if key in keyed:
            problems.append("%s: key %s appears twice" % (side, key))
        keyed[key] = row
    return keyed


def compare_result_rows(before_rows, after_rows, key_columns, tolerance=0.005):
    """Compare the rows of a visual before and after a change. Returns FigureCheck(equal, rows_before, rows_after, problems)."""
    problems = []
    # Step 1: the same columns
    before_columns = list(before_rows[0].keys()) if before_rows else []
    after_columns = list(after_rows[0].keys()) if after_rows else []
    if before_rows and after_rows and set(before_columns) != set(after_columns):
        problems.append("columns differ: before %s, after %s" % (before_columns, after_columns))
        return FigureCheck(False, len(before_rows), len(after_rows), problems)
    for column in key_columns:
        if before_rows and column not in before_columns:
            problems.append("key column %r is not in the rows" % column)
    if problems:
        return FigureCheck(False, len(before_rows), len(after_rows), problems)
    # Step 2: the same keys
    before = rows_by_key(before_rows, key_columns, "before", problems)
    after = rows_by_key(after_rows, key_columns, "after", problems)
    for key in sorted(set(before) - set(after)):
        problems.append("row %s is missing after the change" % (key,))
    for key in sorted(set(after) - set(before)):
        problems.append("row %s is new after the change" % (key,))
    # Step 3: the same figures on every matched row
    figure_columns = [column for column in before_columns if column not in key_columns]
    for key in sorted(set(before) & set(after)):
        for column in figure_columns:
            if not same_value(before[key][column], after[key][column], tolerance):
                problems.append("row %s, %s: before %r, after %r" % (key, column, before[key][column], after[key][column]))
    return FigureCheck(not problems, len(before_rows), len(after_rows), problems)
