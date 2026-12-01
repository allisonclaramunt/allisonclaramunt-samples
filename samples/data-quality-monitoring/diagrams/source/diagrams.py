"""Draw the diagrams of the data-quality-monitoring sample as SVG files.

    python samples/data-quality-monitoring/diagrams/source/diagrams.py
    python tools/diagrams/render_png.py samples/data-quality-monitoring/diagrams/*.svg

Writes 01_architecture.svg, 02_check_run.svg and 03_check_types.svg next to this folder.
Colours, rules and the checklist: tools/diagrams/README.md.
"""
import sys
from pathlib import Path

# samples/<name>/diagrams/source/diagrams.py -> parents[4] is the repository root
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools" / "diagrams"))

from svgkit import FONT, Svg  # noqa: E402

OUT = Path(__file__).resolve().parents[1]
W = 1240
BOX_TEXT = 12.5


# ------------------------------------------------------------------ small helpers
def warn_if_too_wide(lines, width, size=BOX_TEXT):
    """Print a warning when a line will not fit its box (rough width per character)."""
    for i, line in enumerate(lines):
        per_char = size * (0.6 if i == 0 else 0.55)
        if len(line) * per_char > width - 16:
            print(f"  WARNING: '{line}' may not fit a {width} px box")


def box(s, x, y, w, lines, kind, h=None):
    """A box whose height follows its number of lines. Returns (x, y, w, h)."""
    warn_if_too_wide(lines, w)
    h = h or len(lines) * (BOX_TEXT + 5) + 16
    return s.box(x, y, w, h, lines, kind=kind, size=BOX_TEXT)


def db(s, x, y, w, lines, kind, h=None):
    warn_if_too_wide(lines, w)
    h = h or len(lines) * (BOX_TEXT + 5) + 28
    return s.db(x, y, w, h, lines, kind=kind, size=BOX_TEXT)


def badge(s, x, y, label):
    """A dark circle with the step number or letter, on the top-left corner of a box."""
    s.parts.append(f'<circle cx="{x}" cy="{y}" r="12" fill="#37474f"/>')
    s.parts.append(f'<text x="{x}" y="{y + 4.5}" text-anchor="middle" font-family="{FONT}" font-size="12.5" '
                   f'font-weight="700" fill="#ffffff">{label}</text>')


def mid_y(rect):
    return rect[1] + rect[3] / 2


def bottom(rect):
    return rect[1] + rect[3]


def footer(s, y, lines):
    s.text(30, y, lines, size=12, anchor="start", color="#37474f")


# ------------------------------------------------------------------ 01 architecture
def draw_architecture():
    s = Svg(W, 660, "Data-quality monitoring: from check rows to a red run and a report")

    # Inputs: the check rows and the data they check
    config = db(s, 30, 95, 260, ["meta.dq_check", "one row per check: type,", "target table, rule, severity"], "new")
    gold = db(s, 30, 215, 260, ["lh_gold tables", "fact_billing, dim_customer,", "dim_material, fact_returns"],
              "existing")
    bronze = db(s, 30, 335, 260, ["lh_bronze.billing_totals", "source totals per company,",
                                  "for the reconciliation check"], "existing")

    # The daily pipeline
    s.container(350, 70, 450, 360, "pl_orchestrate_monitoring (daily pipeline)")
    runner = box(s, 380, 110, 390, ["nb_run_dq_checks", "runs twice: quality checks, then freshness;",
                                    "one check function per config row;", "returns problem_count to the pipeline"],
                 "new")
    refresh = box(s, 380, 240, 390, ["Refresh monitoring model", "refreshes sm_monitoring before the gate"], "new")
    gate = box(s, 380, 335, 390, ["Fail when any check found a problem", "turns the run red when problem_count > 0",
                                  "in either check run"], "new")
    s.arrow([(575, bottom(runner)), (575, refresh[1] - 2)])
    s.arrow([(575, bottom(refresh)), (575, gate[1] - 2)])
    s.arrow([(290, 135), (378, 135)], label="reads")
    s.arrow([(290, mid_y(gold)), (325, mid_y(gold)), (325, 165), (378, 165)])
    s.arrow([(290, mid_y(bronze)), (340, mid_y(bronze)), (340, 185), (378, 185)])

    # Results in Gold, the model and the report
    s.container(870, 70, 350, 220, "lh_gold: monitoring tables")
    results = db(s, 890, 100, 310, ["dq_result", "records one row per check and run:", "pass / fail / error, failed rows,",
                                    "sample keys, run id"], "changed")
    dim_check = db(s, 890, 210, 310, ["dim_check", "one row per check, rebuilt each run"], "changed")
    model = box(s, 890, 320, 310, ["sm_monitoring", "Direct Lake: Checks Run, Checks", "Passed, Checks Failed, Pass Rate %"],
                "new")
    report = box(s, 890, 420, 310, ["Monitoring report", "built on sm_monitoring;", "not part of this sample"],
                 "existing")
    s.arrow([(770, 140), (888, 140)], label="appends")
    s.arrow([(770, 180), (830, 180), (830, 240), (888, 240)], label="rebuilds", label_at=(800, 180))
    s.arrow([(770, mid_y(refresh)), (850, mid_y(refresh)), (850, mid_y(model)), (888, mid_y(model))],
            label="refreshes", label_at=(810, mid_y(refresh)))
    s.arrow([(1045, bottom(dim_check)), (1045, model[1] - 2)], label="reads both tables",
            label_at=(1052, bottom(dim_check) + 30), label_anchor="start")
    s.arrow([(1045, bottom(model)), (1045, report[1] - 2)])

    # Side logs: the run log and the table lineage
    run_log = db(s, 30, 520, 260, ["meta.run_log", "records each run: start, end,", "status Running / OK / Failed"],
                 "changed", h=80)
    s.arrow([(420, 430), (420, mid_y(run_log)), (292, mid_y(run_log))], label="logs start and end",
            label_at=(428, 470), label_anchor="start")
    builds = box(s, 480, 520, 200, ["Gold build notebooks", "not part of this sample"], "existing", h=80)
    helper = box(s, 760, 520, 200, ["nb_log_lineage", "read_with_lineage notes", "each table a build reads"], "new", h=80)
    lineage = db(s, 1020, 520, 200, ["meta.table_lineage", "records target, source,", "role and run id"], "changed",
                 h=80)
    s.arrow([(680, mid_y(builds)), (758, mid_y(builds))], label="read via")
    s.arrow([(960, mid_y(helper)), (1018, mid_y(helper))], label="writes")

    footer(s, 640, ["The dashed frames show what the pipeline runs and where the results live; the meta tables are in "
                    "the metadata database sqldb_meta. Diagram 2 shows the steps in execution order."])
    s.save(OUT / "01_architecture.svg", auto_legend=True)


# ------------------------------------------------------------------ 02 check run
def draw_check_run():
    s = Svg(W, 876, "One daily run: every check gets a result, and any problem turns the run red")

    # Left: the pipeline activities
    s.container(30, 60, 570, 760, "pl_orchestrate_monitoring: the activities in order")
    x, w, cx, gap = 50, 310, 205, 30
    steps = [
        ["Log run start", "meta.usp_run_log_start opens", "the run with status Running"],
        ["Run quality checks", "nb_run_dq_checks with check_group", "quality: every type but freshness"],
        ["Run freshness checks", "nb_run_dq_checks with check_group", "freshness: age of the source data"],
        ["Refresh monitoring model", "refreshes sm_monitoring before the", "gate, so the report shows the failures"],
    ]
    rects, top = [], 100
    for n, lines in enumerate(steps, start=1):
        rect = box(s, x, top, w, lines, "new")
        badge(s, x, top, str(n))
        if rects:
            s.arrow([(cx, bottom(rects[-1])), (cx, top - 2)])
        rects.append(rect)
        top = bottom(rect) + gap

    dec_cy = top + 65
    s.arrow([(cx, bottom(rects[-1])), (cx, top - 2)])
    s.decision(cx, dec_cy, 270, 130, ["Fail when any check", "found a problem:", "problem_count > 0?"])
    badge(s, cx - 60, top + 10, "5")
    ok_top = dec_cy + 65 + gap
    ok = box(s, x, ok_top, w, ["Log run OK", "closes the run as OK"], "new")
    badge(s, x, ok_top, "6")
    s.arrow([(cx, dec_cy + 65), (cx, ok_top - 2)], label="no", label_at=(cx + 8, dec_cy + 65 + gap / 2 + 4),
            label_anchor="start")

    fx, fw, fcx = 400, 185, 492.5
    found = box(s, fx, dec_cy - 34, fw, ["Checks found problems", "Fail activity: names", "both exit values"], "error")
    s.arrow([(cx + 135, dec_cy), (fx - 2, dec_cy)], label="yes", label_at=(cx + 135 + 29, dec_cy))
    failed = box(s, fx, bottom(found) + gap, fw, ["Log run failed", "closes the run as Failed;", "also runs when a step",
                                                  "1 to 4 failed"], "error")
    badge(s, fx, failed[1], "6")
    s.arrow([(fcx, bottom(found)), (fcx, failed[1] - 2)])
    stop = box(s, fx, bottom(failed) + gap, fw, ["Fail the run", "keeps the pipeline red"], "error")
    badge(s, fx, stop[1], "7")
    s.arrow([(fcx, bottom(failed)), (fcx, stop[1] - 2)])

    # Steps 2 and 3 run the notebook
    for rect in (rects[1], rects[2]):
        s.arrow([(x + w, mid_y(rect)), (638, mid_y(rect))], dashed=True, label="runs the notebook",
                label_at=(500, mid_y(rect)))

    # Right: inside one notebook run
    s.container(640, 60, 580, 760, "Inside nb_run_dq_checks: one run (step 2 or 3)")
    px, pw, pcx = 690, 515, 947.5
    pick = box(s, px, 100, pw, ["select_checks", "keeps the active meta.dq_check rows", "of this run's check_group"],
               "new")
    badge(s, px, 100, "A")
    run = box(s, px, 200, pw, ["run_one_check", "one check at a time, in config order;",
                               "build_check picks the builder of its type"], "new")
    badge(s, px, 200, "B")
    s.arrow([(pcx, bottom(pick)), (pcx, run[1] - 2)])

    out_top, ow = 325, 165
    outcomes = [
        (["error", "the check raised:", "message kept, the", "others still run"], "error", "raised an error"),
        (["fail", "failed_row_count > 0", "sample keys kept"], "error", "found rows"),
        (["pass", "failed_row_count = 0"], "ok", "found none"),
    ]
    result_top = 440
    for i, (lines, kind, label) in enumerate(outcomes):
        ox = px + i * (ow + 10)
        ocx = ox + ow / 2
        rect = box(s, ox, out_top, ow, lines, kind, h=86)
        s.arrow([(ocx, bottom(run)), (ocx, out_top - 2)], label=label, label_at=(ocx + 8, 300), label_anchor="start")
        s.arrow([(ocx, bottom(rect)), (ocx, result_top - 2)])
    result = box(s, px, result_top, pw, ["outcome_result / error_result",
                                         "one result row per check: status, failed rows,",
                                         "sample keys, measured value, run id, run time"], "new")
    s.arrow([(px, mid_y(result)), (665, mid_y(result)), (665, mid_y(run)), (px - 2, mid_y(run))], dashed=True,
            label="next check", label_at=(672, 300), label_anchor="start")
    write = box(s, px, bottom(result) + 36, pw, ["results_to_dataframe, build_check_dimension",
                                                 "append the rows to lh_gold.dq_result and",
                                                 "rebuild lh_gold.dim_check (one row per check)"], "new")
    badge(s, px, write[1], "C")
    s.arrow([(pcx, bottom(result)), (pcx, write[1] - 2)], label="after the last check",
            label_at=(pcx + 8, bottom(result) + 22), label_anchor="start")
    summary = box(s, px, bottom(write) + 30, pw, ["summarise_results", "reads back what was written for this run:",
                                                  "problem_count = failed + errors + checks",
                                                  "with no result; the exit value step 5 reads"], "new")
    badge(s, px, summary[1], "D")
    s.arrow([(pcx, bottom(write)), (pcx, summary[1] - 2)])

    footer(s, 842, ["Numbers = the pipeline's activities in execution order; letters A to D = the steps inside each "
                    "notebook run, in order. Step 6 is",
                    "either Log run OK or Log run failed. A check that errors never counts as zero failed rows."])
    s.save(OUT / "02_check_run.svg", auto_legend=True)


# ------------------------------------------------------------------ 03 check types
def draw_check_types():
    s = Svg(W, 760, "The seven check types: what each one finds")
    rows = [
        ["check_type", "Fails when", "Reads from meta.dq_check", ["failed_row_count /", "measured_value"],
         "Example planted in the sample data", "Result"],
        ["not_null", ["the column is NULL or blank"], ["column_name,", "key_columns (sample keys)"],
         ["failing rows / -"], ["#1 dim_customer.KUNNR: one SYS_B", "customer with a blank KUNNR"], ["fail, 1 row"]],
        ["unique_key", ["a key appears more than once", "(after the row_filter)"], ["key_columns, row_filter"],
         ["rows with a repeated key / -"], ["#3 current dim_customer rows:", "0000100023 twice in SYS_A"],
         ["fail, 2 rows"]],
        ["referential", ["a fact key has no row in the", "dimension (an orphan)"],
         ["column_name, ref_table,", "ref_column"], ["orphan rows / -"],
         ["#5 a fact_billing row for customer", "0000199999, not in dim_customer"], ["fail, 1 row"]],
        ["allowed_values", ["the value is not in the list;", "a blank is not allowed either"],
         ["column_name, allowed_values"], ["failing rows / -"], ["#6 fact_billing.FKART S1;", "allowed: F2, G2, RE"],
         ["fail, 1 row"]],
        ["freshness", ["the newest source extraction is", "older than max_age_hours"],
         ["column_name (the source", "extraction time), max_age_hours"], ["1 / age in hours"],
         ["#7 dim_material extracted 104 h before", "the run (loaded 30 min before); limit 26 h"], ["fail"]],
        ["row_count_min", ["the table has fewer rows", "than min_rows"], ["min_rows"], ["rows short / row count"],
         ["#10 fact_returns is empty;", "min_rows 1"], ["fail, short by 1"]],
        ["reconciliation", ["a group's Gold total differs from the", "source by more than tolerance_pct"],
         ["column_name, key_columns (groups),", "ref_table, ref_column, tolerance_pct"],
         ["failing groups / sum of gaps"], ["#11 NETWR by BUKRS, 0.5 %: 1000 is 4.75", "off (within), 2000 misses 1250.00"],
         ["fail, 1 group"]],
    ]
    widths = [118, 236, 232, 196, 272, 126]
    table_h = s.table(30, 60, widths, rows, size=12)
    note_y = 60 + table_h + 24
    s.text(30, note_y, ["#n = the check_id in meta.dq_check (data/dq_check.csv). The tests run with a fixed run time of "
                        "2026-11-28 06:00 UTC. Checks #2, #4, #8 and #9 pass on the same data."],
           size=12, anchor="start", color="#37474f")

    # The three statuses every result row can have
    t = note_y + 34
    s.text(30, t, ["The status of every result row"], size=13, anchor="start", bold_first=True)
    bw, bh = 380, 86
    box(s, 30, t + 16, bw, ["pass", "the check ran and found nothing:", "failed_row_count = 0"], "ok", h=bh)
    box(s, 30 + bw + 20, t + 16, bw, ["fail", "the check ran and found rows or groups:", "failed_row_count > 0,",
                                      "with up to 5 sample keys"], "error", h=bh)
    box(s, 30 + 2 * (bw + 20), t + 16, bw, ["error", "the check could not run (missing table or",
                                            "column, unknown type): never counted as", "zero failed rows"], "error",
        h=bh)
    s.h = int(t + 16 + bh + 20)
    s.save(OUT / "03_check_types.svg", auto_legend=True)


if __name__ == "__main__":
    draw_architecture()
    draw_check_run()
    draw_check_types()
    print("Wrote the SVG files to", OUT)
