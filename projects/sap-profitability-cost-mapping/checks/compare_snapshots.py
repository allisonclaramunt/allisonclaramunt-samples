"""Compare two snapshots of the Gold fact on a laptop, with the same functions as nb_reconcile_snapshots.

    python checks/compare_snapshots.py data/snapshots/before data/snapshots/after

Step 1, self-test: plant five known faults in a copy of "after"; every one must be found, and the real "after" must be clean.
Step 2, the real comparison: column by column, row by row, formulas on every row.
Exit code 0 = self-test passed and 0 FAIL. Plain Python: no Spark, no connection.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from checks import local_inputs as inputs  # noqa: E402


def run(before_folder, after_folder, out=print):
    """Self-test, then the comparison; returns the exit code."""
    nb = inputs.find_notebook_loader()(inputs.FABRIC / "nb_reconcile_snapshots.Notebook")
    rule, kpi_rows = inputs.read_rule(), inputs.read_kpi_rows()
    before = nb.read_snapshot_csv(str(before_folder), rule["key_columns"])
    after = nb.read_snapshot_csv(str(after_folder), rule["key_columns"])
    # Step 1: the check checks itself
    results = nb.self_test(before, after, rule, kpi_rows)
    out("Self-test (planted faults):")
    for fault, fails in results:
        out("  %-22s %d FAIL" % (fault or "real snapshot", fails))
    passed = nb.self_test_passed(results)
    out("  -> %s" % ("passed: every planted fault found" if passed else "FAILED: the check cannot be trusted"))
    # Step 2: the real comparison
    out("\nBefore vs after:")
    findings = nb.reconcile(before, after, rule, kpi_rows)
    for line in nb.report(findings):
        out("  " + line)
    return 0 if passed and nb.count_fails(findings) == 0 else 1


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: compare_snapshots.py <before folder> <after folder>")
    sys.exit(run(sys.argv[1], sys.argv[2]))
