"""Compare the Gold totals before a hotfix release with the totals after the first data run with the fix.

Usage (from the repository root):
    python checks/compare_before_after.py before.csv after.csv [--reference dev_after.csv] [--rules checks/compare_rules.yml]
    python checks/compare_before_after.py --self-test

The rules (checks/compare_rules.yml) say which column the hotfix corrects and on which rows. For every
closed period the check proves:
1. no key of 'before' is lost;
2. what the hotfix must not touch did not move (other rows: every column; corrected rows: the listed columns);
3. the corrected value really changed, with the right sign (else the fix was not deployed or did not run);
4. the columns built on it moved by exactly its change;
5. with a reference run (DEV), the corrected value equals it within the tolerance (catches "changed, but wrong").
The open period is only shown, because new postings move it.

--self-test plants four faults into the files of data/ (not deployed, an untouched system changed, the fix
too small, rows lost) and passes only if the clean comparison has 0 FAIL and every planted fault is found.
Exit code 0 = no FAIL.
"""

import argparse
import copy
import csv
import sys
from collections import namedtuple
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))

from simple_yaml import read_settings_file  # noqa: E402

PROJECT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_RULES = PROJECT_DIR / "checks" / "compare_rules.yml"
DATA_DIR = PROJECT_DIR / "data"

Finding = namedtuple("Finding", "status check key text")


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

def load_rules(path=DEFAULT_RULES):
    """The comparison rules, with numbers as floats and fixed_where split into (column, value).

    Example: load_rules()["fixed_where"] -> ("source_system", "SYS_B")
    """
    rules = read_settings_file(path)
    column, _, value = rules["fixed_where"].partition("=")
    rules["fixed_where"] = (column.strip(), value.strip())
    for name in ("value_tolerance", "row_tolerance", "reference_tolerance"):
        rules[name] = float(rules[name])
    return rules


def read_totals(path, key_columns):
    """A totals CSV as {key tuple: {column: float}}; blank numbers count as 0.

    Example: read_totals("data/before_totals.csv", ["source_system", "fiscal_year", "currency_type"])
    -> {("SYS_A", "2024", "GROUP"): {"row_count": 4210.0, ...}, ...}
    """
    rows = {}
    with open(str(path), encoding="utf-8-sig", newline="") as handle:
        for record in csv.DictReader(handle):
            key = tuple(record[column] for column in key_columns)
            rows[key] = {column: float(value or 0) for column, value in record.items() if column not in key_columns}
    return rows


# ---------------------------------------------------------------------------
# The rules, one helper each
# ---------------------------------------------------------------------------

def is_close(a, b, tolerance):
    """Equal within an absolute tolerance.

    Example: is_close(10.00, 10.03, 0.05) -> True
    """
    return abs(a - b) <= tolerance


def is_fixed_row(key, rules):
    """True when the hotfix corrects this row.

    Example: is_fixed_row(("SYS_B", "2024", "GROUP"), rules) -> True
    """
    column, value = rules["fixed_where"]
    return key[rules["key_columns"].index(column)] == value


def moved_columns(before_row, after_row, columns, tolerance):
    """The columns whose value moved, as 'name before -> after' texts.

    Example: moved_columns({"a": 1.0}, {"a": 2.0}, ["a"], 0.05) -> ["a 1.00 -> 2.00"]
    """
    return ["%s %.2f -> %.2f" % (c, before_row[c], after_row[c])
            for c in columns if not is_close(before_row[c], after_row[c], tolerance)]


def has_expected_sign(value, sign):
    """True when the value is strictly negative / positive as the rules ask.

    Example: has_expected_sign(-5.0, "negative") -> True
    """
    return value < 0 if sign == "negative" else value > 0


def check_fixed_row(key, before_row, after_row, rules, reference):
    """Rules 3 to 5 for one corrected row; returns findings."""
    name = " ".join(key)
    fixed = rules["fixed_column"]
    delta = after_row[fixed] - before_row[fixed]
    findings = []
    # Rule 3: the fix arrived
    arrived = abs(delta) > rules["value_tolerance"] and has_expected_sign(after_row[fixed], rules["fixed_sign"])
    findings.append(Finding("OK" if arrived else "FAIL", "fix arrived", name,
                            "%s %.2f -> %.2f" % (fixed, before_row[fixed], after_row[fixed])))
    # Rule 4: the columns built on it move by exactly its change
    allowed_gap = max(1.0, after_row.get("row_count", 0) * rules["row_tolerance"])
    off = [c for c in rules["follows_fixed"] if abs((after_row[c] - before_row[c]) - delta) > allowed_gap]
    findings.append(Finding("FAIL" if off else "OK", "follows the fix", name,
                            "move by %.2f%s" % (delta, ", not: " + ", ".join(off) if off else "")))
    # Rule 5: the same value as the reference run
    if reference is not None and key in reference:
        expected = reference[key][fixed]
        same = abs(after_row[fixed] - expected) <= abs(expected) * rules["reference_tolerance"]
        findings.append(Finding("OK" if same else "FAIL", "as in the reference", name,
                                "%s %.2f, reference %.2f" % (fixed, after_row[fixed], expected)))
    return findings


def compare(before, after, rules, reference=None):
    """Every finding of the comparison, in key order.

    Example: [f for f in compare(before, after, rules) if f.status == "FAIL"] -> []
    """
    findings = []
    # Rule 1: no key lost
    lost = sorted(set(before) - set(after))
    findings.append(Finding("FAIL" if lost else "OK", "no key lost", "-",
                            "lost: " + "; ".join(" ".join(k) for k in lost) if lost else "every key is still there"))
    period_index = rules["key_columns"].index(rules["period_column"])
    open_period = max(key[period_index] for key in after) if after else None
    for key in sorted(after):
        name = " ".join(key)
        if key not in before:
            findings.append(Finding("INFO", "new key", name, "not in 'before'"))
            continue
        before_row, after_row = before[key], after[key]
        if key[period_index] == open_period:
            findings.append(Finding("INFO", "open period", name, "rows %d -> %d"
                                    % (before_row.get("row_count", 0), after_row.get("row_count", 0))))
            continue
        # Rule 2: what the fix must not touch did not move
        fixed_row = is_fixed_row(key, rules)
        columns = rules["unchanged_when_fixed"] if fixed_row else sorted(before_row)
        moved = moved_columns(before_row, after_row, columns, rules["value_tolerance"])
        findings.append(Finding("FAIL" if moved else "OK", "unchanged columns", name, "; ".join(moved) or "none moved"))
        if fixed_row:
            findings.extend(check_fixed_row(key, before_row, after_row, rules, reference))
    return findings


def failures(findings):
    """Only the FAIL findings.

    Example: failures([Finding("OK", ...), Finding("FAIL", ...)]) -> [Finding("FAIL", ...)]
    """
    return [finding for finding in findings if finding.status == "FAIL"]


# ---------------------------------------------------------------------------
# Self-test: four planted faults
# ---------------------------------------------------------------------------

def plant_not_deployed(before, after, rules):
    """The fix never ran: the corrected rows look exactly as before."""
    for key in after:
        if key in before and is_fixed_row(key, rules):
            after[key] = dict(before[key])


def plant_untouched_changed(before, after, rules):
    """A row the fix must not touch moved (net sales of the other SAP system, first closed year)."""
    key = sorted(k for k in after if not is_fixed_row(k, rules))[0]
    after[key]["net_sales"] += 1000.0


def plant_fix_too_small(before, after, rules):
    """The fix ran but sums too few fields: half the cost, margins consistent, so only the reference catches it."""
    fixed = rules["fixed_column"]
    for key, row in after.items():
        if key in before and is_fixed_row(key, rules):
            half = (row[fixed] - before[key][fixed]) / 2
            row[fixed] -= half
            for column in rules["follows_fixed"]:
                row[column] -= half


def plant_rows_lost(before, after, rules):
    """The load lost rows of one corrected closed period."""
    key = sorted(k for k in after if is_fixed_row(k, rules))[0]
    after[key]["row_count"] -= 25


PLANTED_FAULTS = (
    ("not deployed", plant_not_deployed, "fix arrived"),
    ("an untouched system changed", plant_untouched_changed, "unchanged columns"),
    ("the fix too small", plant_fix_too_small, "as in the reference"),
    ("rows lost", plant_rows_lost, "unchanged columns"),
)


def self_test(rules, before, after, reference):
    """(clean FAIL count, [(fault name, found?)]): each fault must make its own check fail.

    Example: self_test(rules, before, after, reference) -> (0, [("not deployed", True), ...])
    """
    clean = len(failures(compare(before, after, rules, reference)))
    results = []
    for name, plant, expected_check in PLANTED_FAULTS:
        broken = copy.deepcopy(after)
        plant(before, broken, rules)
        found = any(f.check == expected_check for f in failures(compare(before, broken, rules, reference)))
        results.append((name, found))
    return clean, results


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def print_findings(findings):
    for finding in findings:
        print("%-5s %-22s %-22s %s" % (finding.status, finding.check, finding.key, finding.text))
    print("\n%d FAIL" % len(failures(findings)))


def parse_arguments(argv):
    parser = argparse.ArgumentParser(description="Compare Gold totals before and after a hotfix.")
    parser.add_argument("before", nargs="?", help="Totals before the release (CSV).")
    parser.add_argument("after", nargs="?", help="Totals after the first data run with the fix (CSV).")
    parser.add_argument("--reference", help="Totals of the reference run, e.g. DEV after the fix (CSV).")
    parser.add_argument("--rules", default=str(DEFAULT_RULES), help="Rules file.")
    parser.add_argument("--self-test", action="store_true", help="Plant four faults into data/ and find them.")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_arguments(argv)
    rules = load_rules(args.rules)
    keys = rules["key_columns"]
    if args.self_test:
        before = read_totals(DATA_DIR / "before_totals.csv", keys)
        after = read_totals(DATA_DIR / "after_totals.csv", keys)
        reference = read_totals(DATA_DIR / "reference_totals.csv", keys)
        clean, results = self_test(rules, before, after, reference)
        print("clean comparison: %d FAIL" % clean)
        for name, found in results:
            print("%-6s planted fault: %s" % ("found" if found else "MISSED", name))
        found_count = sum(1 for _, found in results if found)
        print("%d of %d planted faults found" % (found_count, len(results)))
        return 0 if clean == 0 and found_count == len(results) else 1
    if not (args.before and args.after):
        print("give the before and after files, or --self-test")
        return 2
    reference = read_totals(args.reference, keys) if args.reference else None
    findings = compare(read_totals(args.before, keys), read_totals(args.after, keys), rules, reference)
    print_findings(findings)
    return 1 if failures(findings) else 0


if __name__ == "__main__":
    sys.exit(main())
