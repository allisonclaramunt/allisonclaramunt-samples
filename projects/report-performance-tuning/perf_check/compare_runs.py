"""Compare Performance Analyzer exports before and after a measure change, and report a speed-up only when it is safe.

Usage (from this project's folder):

    python -m perf_check.compare_runs ^
        --before data/performance_analyzer/before_run1.json data/performance_analyzer/before_run2.json ^
        --after  data/performance_analyzer/after_run1.json  data/performance_analyzer/after_run2.json ^
        --before-rows data/results/matrix_before.csv --after-rows data/results/matrix_after.csv ^
        --key material,plant

What it does:
    1. Reads every export and lists each visual's duration (whole visual and DAX query), as a range over the runs.
    2. Warns when the before and after runs were not taken at the same moment (shared capacity load moves timings).
    3. Compares the result rows before and after (the figure guard).
    4. Reports "at least N x faster" per visual ONLY when the figure guard passed. Otherwise it lists the
       differences and reports no speed-up at all.

Exit code: 0 = speed-up reported; 2 = figures differ or were not checked (no speed-up reported).
"""

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from perf_check.figure_guard import compare_result_rows, read_result_rows  # noqa: E402
    from perf_check.performance_export import durations_by_visual, export_moment, load_export, save_real_queries  # noqa: E402
else:
    from .figure_guard import compare_result_rows, read_result_rows
    from .performance_export import durations_by_visual, export_moment, load_export, save_real_queries

MAX_GAP_MINUTES = 60


def seconds_range(milliseconds):
    """A list of durations as a range in seconds, the way timings are reported.

    Example: seconds_range([16400, 18150]) -> "16.4-18.2 s"; seconds_range([900]) -> "0.9 s"
    """
    low, high = min(milliseconds) / 1000.0, max(milliseconds) / 1000.0
    if round(low, 1) == round(high, 1):
        return "%.1f s" % low
    return "%.1f-%.1f s" % (low, high)


def at_least_times_faster(before_ms, after_ms):
    """A cautious speed-up: the fastest run before divided by the slowest run after.

    Example: at_least_times_faster([16000, 18000], [7000, 8000]) -> 2.0
    """
    slowest_after = max(after_ms)
    if slowest_after <= 0:
        return None
    return round(min(before_ms) / float(slowest_after), 1)


def same_moment(before_exports, after_exports, max_gap_minutes=MAX_GAP_MINUTES):
    """True when all runs started within max_gap_minutes of each other."""
    moments = [export_moment(export) for export in list(before_exports) + list(after_exports)]
    gap = (max(moments) - min(moments)).total_seconds() / 60.0
    return gap <= max_gap_minutes


def compare_visuals(before_exports, after_exports):
    """One row per visual found in both: title, type, before range, after range, DAX ranges and speed-up."""
    before = durations_by_visual(before_exports)
    after = durations_by_visual(after_exports)
    rows = []
    for key in before:
        if key not in after:
            continue
        rows.append({
            "visual": key,
            "visual_type": before[key]["visual_type"],
            "before": seconds_range(before[key]["total_ms"]),
            "after": seconds_range(after[key]["total_ms"]),
            "before_dax": seconds_range(before[key]["dax_ms"]),
            "after_dax": seconds_range(after[key]["dax_ms"]),
            "times_faster": at_least_times_faster(before[key]["total_ms"], after[key]["total_ms"]),
            "before_ms": before[key]["total_ms"],
            "after_ms": after[key]["total_ms"],
        })
    return sorted(rows, key=lambda row: -max(row["before_ms"]))


def build_report(visual_rows, figure_check, at_same_moment):
    """The report as Markdown text, and the exit code. No figure check, or a failed one = no speed-up."""
    lines = ["# Visual timings before and after", ""]
    if not at_same_moment:
        lines += ["**Warning:** the runs were not taken at the same moment; capacity load can explain part of the "
                  "difference. Measure before and after again in one session.", ""]
    speed_up_allowed = figure_check is not None and figure_check.equal
    if speed_up_allowed:
        lines += ["Figure check passed: %d rows before, %d rows after, every figure equal." %
                  (figure_check.rows_before, figure_check.rows_after), ""]
        lines += ["| Visual | Type | Before | After | DAX before | DAX after | Speed-up |",
                  "|---|---|---|---|---|---|---|"]
        for row in visual_rows:
            speed = "at least %.1f x" % row["times_faster"] if row["times_faster"] else "-"
            lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
                row["visual"], row["visual_type"], row["before"], row["after"],
                row["before_dax"], row["after_dax"], speed))
        return "\n".join(lines) + "\n", 0
    # No speed-up: say why, show the timings without any claim
    if figure_check is None:
        lines += ["**No speed-up reported:** the figures were not checked. Give --before-rows and --after-rows.", ""]
    else:
        lines += ["**No speed-up reported:** the figures differ (%d problems). A faster wrong answer is not a fix." %
                  len(figure_check.problems), ""]
        lines += ["- " + problem for problem in figure_check.problems[:20]]
        lines.append("")
    lines += ["| Visual | Type | Before | After |", "|---|---|---|---|"]
    for row in visual_rows:
        lines.append("| %s | %s | %s | %s |" % (row["visual"], row["visual_type"], row["before"], row["after"]))
    return "\n".join(lines) + "\n", 2


def parse_arguments(argv):
    parser = argparse.ArgumentParser(description="Compare Performance Analyzer exports before and after a change.")
    parser.add_argument("--before", nargs="+", required=True, help="export files taken before the change")
    parser.add_argument("--after", nargs="+", required=True, help="export files taken after the change")
    parser.add_argument("--before-rows", help="CSV with the rows the visual returned before")
    parser.add_argument("--after-rows", help="CSV with the rows the visual returned after")
    parser.add_argument("--key", default="", help="key columns of the rows, comma separated")
    parser.add_argument("--tolerance", type=float, default=0.005, help="largest difference still equal")
    parser.add_argument("--save-queries", help="folder for the real DAX query of each visual (first after export)")
    parser.add_argument("--max-gap-minutes", type=float, default=MAX_GAP_MINUTES)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_arguments(argv if argv is not None else sys.argv[1:])
    before_exports = [load_export(path) for path in args.before]
    after_exports = [load_export(path) for path in args.after]
    if args.save_queries:
        save_real_queries(after_exports[0], args.save_queries)
    figure_check = None
    if args.before_rows and args.after_rows:
        keys = [column.strip() for column in args.key.split(",") if column.strip()]
        figure_check = compare_result_rows(read_result_rows(args.before_rows), read_result_rows(args.after_rows),
                                           keys, args.tolerance)
    report, exit_code = build_report(compare_visuals(before_exports, after_exports), figure_check,
                                     same_moment(before_exports, after_exports, args.max_gap_minutes))
    print(report)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
