"""Compare the old (Synapse) and new (Fabric) outputs of a table, from CSV extracts, and classify the differences.

Three checks per table:
1. row counts;
2. the sum of every numeric column per group key (for example net_value per customer);
3. a checksum of all rows (order-independent), plus a row-by-row comparison on the business key.

Values are normalized first, so that format-only differences are not reported:
"84.3000" = "84.30" = "84.3"; "2026-10-03 00:00:00.000" = "2026-10-03T00:00:00" = "2026-10-03";
leading and trailing blanks are ignored. Columns listed in "ignore" (surrogate keys, load times) are left out:
each system numbers its own keys.

Each row-level difference has a kind:
- missing_in_new  the key exists in the old output only;
- extra_in_new    the key exists in the new output only;
- value_changed   same key, a value differs;
- rounding        same key, a numeric value differs by no more than the tolerance (reported apart, not a failure).

Usage (from the project folder):
    python migration/parity.py                       # data/parity/old vs data/parity/new, exit 1 on a difference

Example:
    report = compare_tables(old_rows, new_rows, TABLES["fact_sales"])
    report["differences"]  # [{"kind": "value_changed", "key": "4500000107|000020", "column": "net_value", ...}]
"""

import csv
import hashlib
import re
import sys
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

SAMPLE = Path(__file__).resolve().parent.parent
TOLERANCE = Decimal("0.01")
DATE_TIME = re.compile(r"^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}:\d{2})(\.\d+)?$")

TABLES = {
    "fact_sales": {
        "keys": ["order_id", "item_no"],
        "numeric": ["quantity", "net_value"],
        "group_by": "customer_id",
        "ignore": ["customer_key"],
    },
    "dim_customer": {
        "keys": ["customer_id"],
        "numeric": [],
        "group_by": "country_code",
        "ignore": ["customer_key", "loaded_at"],
    },
}


# ---------------------------------------------------------------- reading and normalizing

def read_extract(path):
    """Rows of a CSV extract as dicts of strings."""
    with open(str(path), newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def as_decimal(value):
    """Decimal of a text, or None when it is not a number. Example: ' 84.3000 ' -> Decimal('84.3000')."""
    try:
        return Decimal(value.strip())
    except (InvalidOperation, AttributeError):
        return None


def normalize_value(value):
    """The comparable form of one value.

    Examples: '84.3000' -> '84.3'; '5.000' -> '5'; '2026-10-03 00:00:00.000' -> '2026-10-03';
    '2026-10-03T08:15:00' -> '2026-10-03 08:15:00'; ' Contoso ' -> 'Contoso'; None -> ''.
    Codes with leading zeros stay text: '0000100023' keeps its zeros.
    """
    text = "" if value is None else value.strip()
    if re.match(r"^0\d", text):
        return text  # a code such as 0000100023 or 000010, not a number
    number = as_decimal(text)
    if number is not None:
        normalized = number.normalize()
        return "0" if normalized == 0 else format(normalized, "f")
    date_time = DATE_TIME.match(text)
    if date_time:
        day, clock = date_time.group(1), date_time.group(2)
        return day if clock == "00:00:00" else "%s %s" % (day, clock)
    return text


def compared_columns(rows, spec):
    """The columns of an extract minus the ignored ones, in file order."""
    if not rows:
        return []
    return [c for c in rows[0].keys() if c not in spec["ignore"]]


def row_key(row, keys):
    """Business key of a row as one text. Example: '4500000107|000020'."""
    return "|".join(normalize_value(row[k]) for k in keys)


def canonical_row(row, columns):
    """One row as a single comparable text; numbers rounded to the tolerance, so rounding noise does not count."""
    parts = []
    for column in columns:
        value = normalize_value(row.get(column))
        number = as_decimal(value) if not re.match(r"^0\d", value) else None
        if number is not None:
            value = str(number.quantize(TOLERANCE, rounding=ROUND_HALF_UP))
        parts.append(value)
    return "\x1f".join(parts)


# ---------------------------------------------------------------- the three checks

def table_checksum(rows, columns):
    """Order-independent checksum: MD5 over the sorted canonical rows."""
    digest = hashlib.md5()
    for text in sorted(canonical_row(row, columns) for row in rows):
        digest.update(text.encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def sums_per_group(rows, group_by, numeric_columns):
    """{group: {column: Decimal sum}}. Example: {'0000100023': {'net_value': Decimal('1820.50')}}."""
    sums = {}
    for row in rows:
        group = normalize_value(row[group_by]) if group_by else "(all)"
        totals = sums.setdefault(group, {c: Decimal(0) for c in numeric_columns})
        for column in numeric_columns:
            totals[column] += as_decimal(row[column]) or Decimal(0)
    return sums


def sum_mismatches(old_rows, new_rows, spec):
    """Groups whose numeric sums differ by more than the tolerance."""
    old_sums = sums_per_group(old_rows, spec["group_by"], spec["numeric"])
    new_sums = sums_per_group(new_rows, spec["group_by"], spec["numeric"])
    zero = {c: Decimal(0) for c in spec["numeric"]}
    mismatches = []
    for group in sorted(set(old_sums) | set(new_sums)):
        for column in spec["numeric"]:
            old_total = old_sums.get(group, zero)[column]
            new_total = new_sums.get(group, zero)[column]
            if abs(old_total - new_total) > TOLERANCE:
                mismatches.append({"group": group, "column": column, "old": str(old_total), "new": str(new_total)})
    return mismatches


def classify_value(old_value, new_value):
    """None when equal after normalizing; else 'rounding' (within tolerance) or 'value_changed'."""
    old_norm, new_norm = normalize_value(old_value), normalize_value(new_value)
    if old_norm == new_norm:
        return None
    old_number = as_decimal(old_norm) if not re.match(r"^0\d", old_norm) else None
    new_number = as_decimal(new_norm) if not re.match(r"^0\d", new_norm) else None
    if old_number is not None and new_number is not None and abs(old_number - new_number) <= TOLERANCE:
        return "rounding"
    return "value_changed"


def row_differences(old_rows, new_rows, spec, columns):
    """Row-by-row comparison on the business key: (differences, tolerated)."""
    old_by_key = {row_key(r, spec["keys"]): r for r in old_rows}
    new_by_key = {row_key(r, spec["keys"]): r for r in new_rows}
    differences, tolerated = [], []
    for key in sorted(set(old_by_key) | set(new_by_key)):
        if key not in new_by_key:
            differences.append({"kind": "missing_in_new", "key": key, "column": "", "old": "", "new": ""})
            continue
        if key not in old_by_key:
            differences.append({"kind": "extra_in_new", "key": key, "column": "", "old": "", "new": ""})
            continue
        for column in columns:
            kind = classify_value(old_by_key[key].get(column), new_by_key[key].get(column))
            if kind:
                line = {"kind": kind, "key": key, "column": column,
                        "old": old_by_key[key].get(column), "new": new_by_key[key].get(column)}
                (tolerated if kind == "rounding" else differences).append(line)
    return differences, tolerated


def compare_tables(old_rows, new_rows, spec):
    """The full report of one table."""
    columns = compared_columns(old_rows or new_rows, spec)
    differences, tolerated = row_differences(old_rows, new_rows, spec, columns)
    return {
        "row_count_old": len(old_rows),
        "row_count_new": len(new_rows),
        "checksum_old": table_checksum(old_rows, columns),
        "checksum_new": table_checksum(new_rows, columns),
        "sum_mismatches": sum_mismatches(old_rows, new_rows, spec),
        "differences": differences,
        "tolerated": tolerated,
    }


def is_clean(report):
    """True when the new output matches the old one (rounding within tolerance allowed)."""
    return (report["row_count_old"] == report["row_count_new"] and report["checksum_old"] == report["checksum_new"]
            and not report["sum_mismatches"] and not report["differences"])


# ---------------------------------------------------------------- command line

def compare_folders(old_folder, new_folder, tables=None):
    """{table: report} for every configured table that has an extract in both folders."""
    reports = {}
    for table, spec in sorted((tables or TABLES).items()):
        old_path, new_path = Path(old_folder) / (table + ".csv"), Path(new_folder) / (table + ".csv")
        if old_path.exists() and new_path.exists():
            reports[table] = compare_tables(read_extract(old_path), read_extract(new_path), spec)
    return reports


def print_report(table, report):
    status = "OK" if is_clean(report) else "DIFFERENT"
    print("%-14s %s  rows %d / %d  checksum %s" % (table, status, report["row_count_old"], report["row_count_new"],
                                                   "equal" if report["checksum_old"] == report["checksum_new"] else "differs"))
    for line in report["differences"] + report["tolerated"]:
        print("    %-14s key %s  %s: %s -> %s" % (line["kind"], line["key"], line["column"], line["old"], line["new"]))
    for line in report["sum_mismatches"]:
        print("    sum mismatch   group %s  %s: %s -> %s" % (line["group"], line["column"], line["old"], line["new"]))


def main(argv):
    old_folder = argv[1] if len(argv) > 1 else SAMPLE / "data" / "parity" / "old"
    new_folder = argv[2] if len(argv) > 2 else SAMPLE / "data" / "parity" / "new"
    reports = compare_folders(old_folder, new_folder)
    for table, report in reports.items():
        print_report(table, report)
    return 0 if all(is_clean(r) for r in reports.values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
