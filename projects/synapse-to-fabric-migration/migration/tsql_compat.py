"""Flag dedicated SQL pool features that Fabric Warehouse does not support or handles differently.

Each rule has a pattern, a status ("not supported" or "handled differently"), an effort (Medium = a local
edit, High = a redesign) and a suggested rewrite. Comments and string literals are ignored, so a note about
DISTRIBUTION in a comment is not a finding. The rules reflect the Fabric Warehouse limits at the time of
writing: check the current documentation before relying on one.

Usage (from the project folder):
    python migration/tsql_compat.py current/sqlpool        # lists every finding, exit code 1 if any
    python migration/tsql_compat.py target/warehouse       # the rewritten scripts: no findings

Example:
    >>> [f["rule"] for f in check_sql("CREATE TABLE t (a INT) WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);")]
    ['distribution', 'heap_or_clustered_index']
"""

import re
import sys
from pathlib import Path

SAMPLE = Path(__file__).resolve().parent.parent

NOT_SUPPORTED = "not supported"
DIFFERENT = "handled differently"

RULES = [
    {
        "rule": "distribution",
        "pattern": r"\bDISTRIBUTION\s*=\s*(HASH\s*\([^)]*\)|ROUND_ROBIN|REPLICATE)",
        "status": NOT_SUPPORTED,
        "effort": "Medium",
        "suggestion": "Remove the DISTRIBUTION option: Fabric Warehouse distributes the data itself.",
    },
    {
        "rule": "clustered_columnstore",
        "pattern": r"\bCLUSTERED\s+COLUMNSTORE\s+INDEX\b",
        "status": NOT_SUPPORTED,
        "effort": "Medium",
        "suggestion": "Remove it: every Fabric Warehouse table is stored as columnar Delta Parquet already.",
    },
    {
        "rule": "heap_or_clustered_index",
        "pattern": r"\bHEAP\b|\bCLUSTERED\s+INDEX\s*\(",
        "status": NOT_SUPPORTED,
        "effort": "Medium",
        "suggestion": "Remove the HEAP / CLUSTERED INDEX option; there is no index choice in Fabric Warehouse.",
    },
    {
        "rule": "table_partition",
        "pattern": r"\bPARTITION\s*\(\s*\w+\s+RANGE\b",
        "status": NOT_SUPPORTED,
        "effort": "Medium",
        "suggestion": "Remove the PARTITION clause; filter on the column instead (files are pruned on statistics).",
    },
    {
        "rule": "materialized_view",
        "pattern": r"\b(CREATE|ALTER)\s+MATERIALIZED\s+VIEW\b",
        "status": NOT_SUPPORTED,
        "effort": "High",
        "suggestion": "Rewrite as a plain view, or as a table that the load procedure refreshes; drop the REBUILD step.",
    },
    {
        "rule": "identity",
        "pattern": r"\bIDENTITY\s*\(",
        "status": DIFFERENT,
        "effort": "Medium",
        "suggestion": "Fabric Warehouse IDENTITY takes no seed or increment, works on BIGINT only and gives no consecutive "
                      "values. Use BIGINT IDENTITY, or build the key in the load: current MAX + ROW_NUMBER().",
    },
    {
        "rule": "external_object",
        "pattern": r"\bCREATE\s+EXTERNAL\s+(TABLE|DATA\s+SOURCE|FILE\s+FORMAT)\b",
        "status": NOT_SUPPORTED,
        "effort": "High",
        "suggestion": "Land the files in a lakehouse (a OneLake shortcut over the container) and read the Delta table "
                      "with a cross-database query, e.g. lh_silver.dbo.kna1.",
    },
    {
        "rule": "rename_object",
        "pattern": r"\bRENAME\s+OBJECT\b",
        "status": DIFFERENT,
        "effort": "Medium",
        "suggestion": "RENAME OBJECT is Synapse syntax: use sp_rename, or replace the rows with DELETE + INSERT in one transaction.",
    },
    {
        "rule": "pdw_dmv",
        "pattern": r"\bsys\.dm_pdw_\w+",
        "status": NOT_SUPPORTED,
        "effort": "Medium",
        "suggestion": "Use the queryinsights views (queryinsights.exec_requests_history) or log the row count directly.",
    },
    {
        "rule": "workload_management",
        "pattern": r"\bCREATE\s+WORKLOAD\s+(GROUP|CLASSIFIER)\b",
        "status": NOT_SUPPORTED,
        "effort": "High",
        "suggestion": "Remove: the Fabric capacity isolates the workloads; size or split capacities instead.",
    },
    {
        "rule": "unicode_text_type",
        "pattern": r"\bN(VAR)?CHAR\b|\bNTEXT\b",
        "status": NOT_SUPPORTED,
        "effort": "Medium",
        "suggestion": "Use VARCHAR / CHAR with the same length: Fabric Warehouse stores text as UTF-8.",
    },
    {
        "rule": "datetime_type",
        "pattern": r"\b(SMALL)?DATETIME\b",
        "status": NOT_SUPPORTED,
        "effort": "Medium",
        "suggestion": "Use DATETIME2(6).",
    },
    {
        "rule": "money_type",
        "pattern": r"\b(SMALL)?MONEY\b",
        "status": NOT_SUPPORTED,
        "effort": "Medium",
        "suggestion": "Use DECIMAL(19,4).",
    },
    {
        "rule": "tinyint_type",
        "pattern": r"\bTINYINT\b",
        "status": NOT_SUPPORTED,
        "effort": "Medium",
        "suggestion": "Use SMALLINT.",
    },
]

COMPILED = [(rule, re.compile(rule["pattern"], re.IGNORECASE)) for rule in RULES]


def blanked(text):
    """The same text with every character but line breaks turned into a space."""
    return "".join("\n" if ch == "\n" else " " for ch in text)


def code_only(sql):
    """Blank out comments and the inside of string literals, keeping lengths and line breaks.

    Only code is left to match, and line numbers stay right.
    Example: "SELECT 'MONEY' -- HEAP" -> "SELECT '     '        ".
    A quoted '--' is part of a string, so it does not start a comment.
    """
    result = []
    i, n = 0, len(sql)
    while i < n:
        two = sql[i:i + 2]
        if sql[i] == "'":
            end = sql.find("'", i + 1)
            end = n - 1 if end == -1 else end
            result.append("'" + blanked(sql[i + 1:end]) + "'")
            i = end + 1
        elif two == "--":
            end = sql.find("\n", i)
            end = n if end == -1 else end
            result.append(" " * (end - i))
            i = end
        elif two == "/*":
            end = sql.find("*/", i + 2)
            end = n if end == -1 else end + 2
            result.append(blanked(sql[i:end]))
            i = end
        else:
            result.append(sql[i])
            i += 1
    return "".join(result)


def line_of(text, position):
    """1-based line number of a character position. Example: line_of("a\\nb", 2) -> 2."""
    return text.count("\n", 0, position) + 1


def check_sql(sql, source="<sql>"):
    """Every finding in one T-SQL text, in line order.

    A finding: {"source", "line", "rule", "status", "effort", "found", "suggestion"}.
    """
    code = code_only(sql)
    findings = []
    for rule, pattern in COMPILED:
        for match in pattern.finditer(code):
            findings.append({
                "source": source,
                "line": line_of(code, match.start()),
                "rule": rule["rule"],
                "status": rule["status"],
                "effort": rule["effort"],
                "found": " ".join(match.group(0).split()),
                "suggestion": rule["suggestion"],
            })
    return sorted(findings, key=lambda f: (f["line"], f["rule"]))


def check_folder(folder):
    """Findings of every .sql file in a folder, file by file in name order."""
    findings = []
    for path in sorted(Path(folder).glob("*.sql")):
        findings.extend(check_sql(path.read_text(encoding="utf-8"), source=path.name))
    return findings


def effort_of(findings):
    """Overall effort of a list of findings: High beats Medium; no finding is Low."""
    efforts = set(f["effort"] for f in findings)
    if "High" in efforts:
        return "High"
    if "Medium" in efforts:
        return "Medium"
    return "Low"


def main(argv):
    folder = argv[1] if len(argv) > 1 else SAMPLE / "current" / "sqlpool"
    findings = check_folder(folder)
    for f in findings:
        print("%s:%d  [%s, %s]  %s  ->  %s" % (f["source"], f["line"], f["status"], f["rule"], f["found"], f["suggestion"]))
    print("%d finding(s) in %s" % (len(findings), folder))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
