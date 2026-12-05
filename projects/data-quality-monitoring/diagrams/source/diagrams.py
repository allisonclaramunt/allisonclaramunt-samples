"""Draw the diagrams of the data-quality-monitoring project as SVG files.

    python projects/data-quality-monitoring/diagrams/source/diagrams.py
    python tools/diagrams/render_png.py projects/data-quality-monitoring/diagrams/*.svg

Writes 01_architecture.svg, 02_check_run.svg, 03_check_types.svg, 04_data_model.svg, 05_folder_map.svg,
06_tests.svg, 07_freshness.svg and 08_error_vs_fail.svg next to this folder.
Colours, rules and the checklist: tools/diagrams/README.md.
"""
import sys
from html import escape
from pathlib import Path

# projects/<name>/diagrams/source/diagrams.py -> parents[4] is the repository root
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools" / "diagrams"))

from svgkit import FONT, STYLE, Svg  # noqa: E402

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
                                    "one check function per control row;", "returns problem_count to the pipeline"],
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
    report = box(s, 890, 420, 310, ["Monitoring report", "built on sm_monitoring;", "not part of this project"],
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
    builds = box(s, 480, 520, 200, ["Gold build notebooks", "not part of this project"], "existing", h=80)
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
    run = box(s, px, 200, pw, ["run_one_check", "one check at a time, in control-row order;",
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
         "Example planted in the fake data", "Result"],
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


# ------------------------------------------------------------------ helpers for tables, trees and cards
ROW_H = 17


def raw_text(s, x, y, text, size=12, weight="400", color="#263238", anchor="start"):
    """One line of text with a free font weight."""
    s.parts.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="{FONT}" font-size="{size}" '
                   f'font-weight="{weight}" fill="{color}">{escape(text)}</text>')


def warn_if_longer(text, width, per_char):
    if len(text) * per_char > width:
        print(f"  WARNING: '{text}' may not fit {width} px")


def entity(s, x, y, w, name, purpose, columns, kind, name_w=118, key_w=34):
    """A table card: the table name (bold), what it is for, then one line per column: name, key marker, meaning.

    columns = list of (column, key, meaning); a meaning may be a list of lines.
    Returns the rectangle and the middle y of each column's line, to start or end an arrow there.
    """
    fill, stroke, color = STYLE[kind]
    s._use(kind)
    head_h = 30 + 16 * len(purpose) + 4
    n_lines = sum(len(m) if isinstance(m, list) else 1 for _, _, m in columns)
    h = head_h + n_lines * ROW_H + 8
    s.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{stroke}" '
                   f'stroke-width="1.6"/>')
    raw_text(s, x + 12, y + 21, name, size=13, weight="700", color=color)
    warn_if_longer(name, w - 24, 7.6)
    for i, line in enumerate(purpose):
        raw_text(s, x + 12, y + 38 + i * 16, line, size=12, color=color)
        warn_if_longer(line, w - 24, 6.3)
    s.parts.append(f'<line x1="{x + 8}" y1="{y + head_h - 2}" x2="{x + w - 8}" y2="{y + head_h - 2}" '
                   f'stroke="{stroke}" stroke-width="0.8" opacity="0.6"/>')
    row_y, cy = {}, y + head_h + 12
    meaning_x = x + 12 + name_w + key_w
    for column, key, meaning in columns:
        lines = meaning if isinstance(meaning, list) else [meaning]
        raw_text(s, x + 12, cy, column, size=12, weight="600")
        warn_if_longer(column, name_w - 6, 7.0)
        if key:
            raw_text(s, x + 12 + name_w, cy, key, size=10.5, weight="700", color=stroke)
        for j, line in enumerate(lines):
            raw_text(s, meaning_x, cy + j * ROW_H, line, size=12, color="#37474f")
            warn_if_longer(line, x + w - meaning_x - 8, 6.3)
        row_y[column] = cy - 4
        cy += ROW_H * len(lines)
    return (x, y, w, h), row_y


def tree_table(s, top, widths, headers, rows, row_h=30):
    """A folder tree with two description columns. rows = (depth, name, what, serves, is_folder).

    Folders get a grey band; each file gets a small green square (built in this project)."""
    x0 = 30
    total_w = sum(widths)
    s.parts.append(f'<rect x="{x0}" y="{top}" width="{total_w}" height="{row_h}" fill="#37474f"/>')
    cx = x0
    for head, width in zip(headers, widths):
        raw_text(s, cx + 10, top + 20, head, size=12.5, weight="700", color="#ffffff")
        cx += width
    mids = []
    for i, (depth, name, what, serves, is_folder) in enumerate(rows):
        y = top + row_h * (i + 1)
        band = "#eceff1" if is_folder else ("#ffffff" if i % 2 else "#f7f9fa")
        s.parts.append(f'<rect x="{x0}" y="{y}" width="{total_w}" height="{row_h}" fill="{band}" '
                       f'stroke="#cfd8dc" stroke-width="0.8"/>')
        mid = y + row_h / 2
        mids.append(mid)
        icon_x = x0 + 12 + depth * 22
        if is_folder:
            s.parts.append(f'<path d="M{icon_x},{mid - 5} h5 l2,2 h7 v9 h-14 z" fill="#b0bec5" stroke="#546e7a" '
                           f'stroke-width="1"/>')
        else:
            fill, stroke, _ = STYLE["new"]
            s._use("new")
            s.parts.append(f'<rect x="{icon_x + 1}" y="{mid - 6}" width="12" height="12" rx="2" fill="{fill}" '
                           f'stroke="{stroke}" stroke-width="1.2"/>')
        weight = "700" if (is_folder or depth == 0) else "600"
        raw_text(s, icon_x + 20, mid + 4.5, name, size=12.5, weight=weight)
        warn_if_longer(name, widths[0] - (icon_x + 20 - x0) - 6, 7.0)
        raw_text(s, x0 + widths[0] + 10, mid + 4.5, what, size=12.5, color="#37474f")
        warn_if_longer(what, widths[1] - 16, 6.6)
        raw_text(s, x0 + widths[0] + widths[1] + 10, mid + 4.5, serves, size=12.5, weight="600", color="#1b5e20")
        warn_if_longer(serves, widths[2] - 16, 7.0)
        # Tree line from the parent folder
        if depth > 0:
            parent = max(j for j in range(i) if rows[j][0] == depth - 1)
            vx = x0 + 12 + (depth - 1) * 22 + 7
            s.parts.append(f'<path d="M{vx},{mids[parent] + 7} V{mid} H{icon_x - 2}" fill="none" '
                           f'stroke="#90a4ae" stroke-width="1.2"/>')
    return top + row_h * (len(rows) + 1)



# ------------------------------------------------------------------ 04 data model
def draw_data_model():
    s = Svg(W, 1150, "Data model: the check control table, the logs, the result tables and the monitoring model's star")

    # Metadata database
    s.container(30, 60, 1180, 610, "sqldb_meta (schema meta)")
    snapshot, _ = entity(s, 45, 95, 530, "meta.permission_snapshot", [
        "the latest permission scan; replaced on each scan"], [
        ("item_type", "", "workspace or dataset"),
        ("item_id, item_name", "", "the workspace or dataset"),
        ("principal_id, principal_name", "", "who has the access"),
        ("principal_type", "", "user, group or service_principal"),
        ("access_right", "", "for example Admin, Member, Viewer, Read"),
        ("scanned_at", "", "time of the scan"),
    ], "changed", name_w=200)
    history, _ = entity(s, 640, 95, 555, "meta.permission_history", [
        "records who could see what, and since when (SCD2);",
        "v_permission_changes lists every grant, change and revoke"], [
        ("permission_version_id", "PK", "identity"),
        ("item_type, item_id, principal_id", "BK", "one permission"),
        ("item_name, principal_name", "", "as in the scan"),
        ("principal_type, access_right", "", "the right in this version"),
        ("valid_from", "", "scan time the version started"),
        ("valid_to", "", "scan time it ended; 9999-12-31 if open"),
        ("is_current", "", "1 on the open version; one per key"),
    ], "changed", name_w=240)
    s.arrow([(575, mid_y(snapshot)), (638, mid_y(snapshot))], label="load", label_at=(606, mid_y(snapshot)))

    dq_check, _ = entity(s, 45, 325, 380, "meta.dq_check", [
        "one row per check (11 seed rows); a CHECK", "constraint per type requires its fields"], [
        ("check_id", "PK", "carried by every result"),
        ("check_name", "", "the check in plain words"),
        ("check_type", "", "one of the 7 check types"),
        ("target_*", "", "workspace, lakehouse, table"),
        ("column_name", "", "the column checked"),
        ("key_columns", "", "sample keys, the key or groups"),
        ("row_filter", "", "optional: is_current = '1'"),
        ("ref_*", "", "2nd table: dimension or source"),
        ("allowed_values", "", "list for allowed_values"),
        ("max_age_hours", "", "limit for freshness"),
        ("min_rows", "", "limit for row_count_min"),
        ("tolerance_pct", "", "limit for reconciliation"),
        ("severity", "", "high, medium or low"),
        ("is_active", "", "1 = the runner picks it up"),
        ("created_at", "", "when the row was added"),
    ], "new", name_w=118, key_w=30)
    run_log, _ = entity(s, 440, 325, 370, "meta.run_log", [
        "records each pipeline run: when it", "started, when it ended, and how"], [
        ("run_log_id", "PK", "identity"),
        ("run_id", "UQ", "the pipeline run id"),
        ("pipeline_name", "UQ", "unique together with run_id"),
        ("started_at", "", "set by usp_run_log_start"),
        ("ended_at", "", "NULL while Running"),
        ("status", "", "Running, then OK or Failed"),
        ("message", "", "why, in plain words"),
    ], "changed", name_w=110, key_w=30)
    lineage, _ = entity(s, 825, 325, 370, "meta.table_lineage", [
        "records which tables each target read,", "per run and role"], [
        ("lineage_id", "PK", "identity"),
        ("run_id", "UQ", "the run that read the source"),
        ("target_table", "UQ", "lakehouse.table that was built"),
        ("source_table", "UQ", "table read; never the target"),
        ("source_role", "UQ", ["grain, text, master_data,", "lookup or fact_source"]),
        ("recorded_at", "", "when the row was written"),
    ], "changed", name_w=110, key_w=30)
    box(s, 440, 553, 755, ["Procedures and views of the logs",
                           "usp_run_log_start opens a run as Running; usp_run_log_end closes it as OK or Failed and stops",
                           "when no run is open. v_run_log_open: runs still Running after 12 hours. v_table_lineage_latest:",
                           "the sources of each target in its latest run. usp_load_permission_history: scan to history."],
        "plain")

    # Gold monitoring tables and the model's star
    s.container(30, 720, 1180, 345, "lh_gold: the monitoring tables, read by sm_monitoring", title_x=800)
    dim_check, check_rows = entity(s, 45, 760, 300, "dim_check", [
        "one row per check_id, rebuilt", "each run; a repeated id stops it"], [
        ("check_id", "PK", "from meta.dq_check"),
        ("check_name", "", "the check"),
        ("check_type", "", "one of the 7 types"),
        ("target_table", "", "lakehouse.table"),
        ("severity", "", "high, medium, low"),
    ], "changed", name_w=100, key_w=30)
    result, result_rows = entity(s, 445, 760, 400, "dq_result", [
        "records one row per check and run;", "appended by nb_run_dq_checks"], [
        ("check_id", "FK", "to dim_check"),
        ("check_name", "", "the check in plain words"),
        ("check_type", "", "one of the 7 types"),
        ("target_table", "", "lakehouse.table checked"),
        ("status", "", "pass, fail or error"),
        ("failed_row_count", "", "rows found; NULL on error"),
        ("measured_value", "", "age in hours, rows, sum of gaps"),
        ("sample_keys", "", "up to 5 keys of failing rows"),
        ("error_message", "", "why the check could not run"),
        ("run_id", "", "the pipeline run"),
        ("run_at", "", "run time (UTC)"),
        ("run_date", "FK", "to dim_date"),
    ], "changed", name_w=128, key_w=30)
    dim_date, date_rows = entity(s, 945, 760, 260, "dim_date", [
        "calendar for the run date;", "not built by this project"], [
        ("date", "PK", "the day"),
        ("year", "", ""),
        ("month", "", "1 to 12"),
        ("month_name", "", "sorted by month"),
    ], "existing", name_w=100, key_w=30)
    box(s, 45, 945, 300, ["sm_monitoring measures", "Checks Run: rows of dq_result", "Checks Passed: status pass",
                          "Checks Failed: fail or error", "Pass Rate %: passed / run"], "new")
    box(s, 945, 930, 260, ["sm_monitoring source", "Direct Lake on the SQL", "endpoint of lh_gold"], "plain")

    # Relationships
    s.arrow([(445, result_rows["check_id"]), (347, check_rows["check_id"])], label="many to one",
            label_at=(396, result_rows["check_id"]))
    rd, dd = result_rows["run_date"], date_rows["date"]
    s.arrow([(845, rd), (895, rd), (895, dd), (943, dd)], label="many to one", label_at=(895, 930))
    s.arrow([(195, bottom(dq_check)), (195, dim_check[1] - 2)], label="one row per check",
            label_at=(203, 700), label_anchor="start")
    s.arrow([(400, bottom(dq_check)), (400, 695), (560, 695), (560, result[1] - 2)],
            label="one result per check and run", label_at=(568, 712), label_anchor="start")

    footer(s, 1092, ["Key markers: PK primary key, BK the key of one permission, UQ part of a unique key, FK points "
                     "to another table. The dashed frames show where each table lives.",
                     "The permission tables are filled by their own scan; the daily pipeline writes run_log, dq_result "
                     "and dim_check. The model relates dq_result to dim_check and dim_date."])
    s.save(OUT / "04_data_model.svg", auto_legend=True)


# ------------------------------------------------------------------ 05 folder map
def draw_folder_map():
    rows = [
        (0, "projects/data-quality-monitoring/", "the project; it runs on its own", "", True),
        (1, "README.md", "what the project shows, its diagrams, how it is tested", "reading", False),
        (1, "diagram.md", "the flow as one Mermaid diagram", "reading", False),
        (1, "diagrams/", "the eight pictures of the README (01 to 08)", "reading", True),
        (2, "source/diagrams.py", "draws every picture with tools/diagrams/svgkit.py", "", False),
        (1, "fabric/", "the Fabric items, in Fabric git format", "", True),
        (2, "pl_orchestrate_monitoring.DataPipeline", "the daily pipeline: run log, checks, model refresh, gate",
         "steps 1 to 7", False),
        (2, "nb_run_dq_checks.Notebook", "the check runner: one check function per control row", "steps 2 and 3",
         False),
        (2, "sm_monitoring.SemanticModel", "Direct Lake model: dq_result, dim_check, dim_date; 4 measures", "step 4",
         False),
        (2, "nb_log_lineage.Notebook", "shared read helper that writes meta.table_lineage", "Gold builds (side log)",
         False),
        (1, "sql/", "T-SQL for sqldb_meta: tables, procedures, views, seed rows", "", True),
        (2, "01_meta_dq_check.sql", "the check table, per-type constraints, 11 seed checks", "steps 2 and 3",
         False),
        (2, "02_meta_run_log.sql", "the run log, start and end procedures, open-run view", "steps 1 and 6", False),
        (2, "03_meta_lineage.sql", "table lineage per run, latest-sources view", "side log", False),
        (2, "04_permission_history.sql", "permission snapshot, SCD2 history, load procedure, change view",
         "side log (own scan)", False),
        (1, "data/", "fake SAP-shaped tables with planted violations", "local tests", True),
        (2, "dq_check.csv", "the same 11 checks as the SQL seed", "steps 2 and 3", False),
        (2, "lh_gold/*.csv", "dim_customer, dim_material, fact_billing, fact_returns (empty)", "steps 2 and 3",
         False),
        (2, "lh_bronze/billing_totals.csv", "source totals per company, for the reconciliation check", "step 2",
         False),
        (1, "tests/", "pytest on a local Spark session", "local tests", True),
        (2, "conftest.py", "fixtures: both notebooks, every fake table, the check rows", "all tests", False),
        (2, "dq_sample_helpers.py", "fixed run time 2026-11-28 06:00 UTC, local reader, make_check", "all tests",
         False),
        (2, "test_<topic>.py", "three test modules: what each proves is in diagram 06", "", False),
    ]
    s = Svg(W, 60 + 30 * (len(rows) + 1) + 70, "Folder map: what each folder and file is, and which step it serves")
    end = tree_table(s, 60, [400, 520, 260], ["Folder or file", "What it is", "Serves"], rows)
    footer(s, end + 28, ["Step numbers = the activities of pl_orchestrate_monitoring, in execution order (diagram 02): "
                         "1 log start, 2 quality checks, 3 freshness checks, 4 model refresh, 5 gate, 6 log end, 7 fail.",
                         "Grey rows are folders. A side log is written outside the daily pipeline."])
    s.save(OUT / "05_folder_map.svg", auto_legend=True)


# ------------------------------------------------------------------ 06 tests
def draw_tests():
    modules = [
        (["test_dq_check_types.py", "the seven check types"],
         ["Each check finds exactly what was planted",
          "the 11 checks give the planted status, failed rows and sample keys",
          "measured values: 104 h, 8 h, 12 rows, 0 rows, 1254.75 of gaps",
          "a blank counts as missing; unique_key keeps to its row filter",
          "clean data passes one check of every type",
          "freshness reads the data's age, not the refresh time; an empty table fails",
          "reconciliation: 0.5 % and 0.15 % pass company 1000, 0.1 % fails it;",
          "a group missing on one side fails"],
         ["data/dq_check.csv", "data/lh_gold/*.csv and", "lh_bronze/billing_totals.csv;", "inline clean tables;",
          "run time 2026-11-28 06:00 UTC"]),
        (["test_dq_runner.py", "the check runner"],
         ["A broken check becomes error; the rest still run",
          "a missing table, a misspelt type, a missing column, a bad control value",
          "become error with the reason; failed_row_count stays NULL, never 0",
          "one result shape; 11 result rows, 7 of them fail",
          "summary: 11 checks, 4 passed, 7 failed; problem_count 7",
          "a check with no result counts: check 9 left out gives problem_count 8",
          "quality and freshness groups split; an inactive check is skipped",
          "dim_check: one row per check, stops on a repeated id; own workspace paths"],
         ["data/dq_check.csv", "and the fake tables;", "broken check rows 21 to 24", "built with make_check"]),
        (["test_monitoring_lineage.py", "the lineage helper"],
         ["Every source read is logged once, with its role",
          "read_with_lineage notes each table it reads",
          "a table read twice gives one lineage row",
          "an unknown role is refused before anything is read",
          "the sources_json parameter becomes rows with the table's columns"],
         ["inline tables", "lh_silver.vbrp, lh_silver.kna1;", "source lists with the roles",
          "grain, text, master_data, lookup"]),
    ]
    s = Svg(W, 800, "How it is tested: each test module, what it proves and the fake data it uses")
    box(s, 30, 60, 370, ["conftest.py (repository root)", "one local SparkSession (UTC); load_notebook",
                         "skips the cells marked # fabric-only"], "existing")
    box(s, 435, 60, 370, ["tests/conftest.py", "fixtures: both notebooks, every fake table", "by lakehouse.table, the check rows"],
        "new")
    box(s, 840, 60, 370, ["dq_sample_helpers.py", "fixed run time 2026-11-28 06:00 UTC, a local", "table reader, make_check"],
        "new")
    s.text(30, 160, ["Every test module below uses the three shared files above."], size=12, anchor="start",
           color="#37474f")
    for x, head in [(30, "Test module"), (330, "What it proves"), (920, "Fake data it uses")]:
        s.text(x, 192, [head], size=13, anchor="start", bold_first=True)
    top = 207
    for module, proves, data in modules:
        proves_box = box(s, 330, top, 530, proves, "ok")
        box(s, 30, top, 240, module, "new", h=proves_box[3])
        box(s, 920, top, 290, data, "existing", h=proves_box[3])
        y = mid_y(proves_box)
        s.arrow([(270, y), (328, y)], label="proves", label_at=(299, y))
        s.arrow([(860, y), (918, y)], label="using", label_at=(889, y))
        top = bottom(proves_box) + 20
    box(s, 30, top + 10, 1180, ["Run from the repository root",
                                ".venv\\Scripts\\python -m pytest projects/data-quality-monitoring/tests"], "plain")
    s.h = int(top + 10 + 50 + 20)
    s.save(OUT / "06_tests.svg", auto_legend=True)


# ------------------------------------------------------------------ 07 freshness
def bar(s, x, y, w, h, kind):
    fill, stroke, _ = STYLE[kind]
    s._use(kind)
    s.parts.append(f'<rect x="{x}" y="{y}" width="{max(w, 4)}" height="{h}" rx="3" fill="{fill}" stroke="{stroke}" '
                   f'stroke-width="1.6"/>')


def draw_freshness():
    s = Svg(W, 760, "Freshness: the age of the source data at run time, not the time of the last load")
    s.text(30, 70, ["Age at run time, run_at 2026-11-28 06:00 UTC; the limit is max_age_hours = 26"], size=13,
           anchor="start", bold_first=True)
    x0, per_hour, bar_h = 360, 7, 30
    rows = [
        ("dim_material, source_extracted_at", "newest 2026-11-23 22:00 (check 7)", 104.0, "error",
         "104.0 h: fail"),
        ("dim_material, gold_loaded_at", "2026-11-28 05:30 (never read)", 0.5, "existing",
         "0.5 h: would pass"),
        ("fact_billing, source_extracted_at", "newest 2026-11-27 22:00 (check 8)", 8.0, "ok", "8.0 h: pass"),
        ("fact_returns (empty table)", "no source_extracted_at value", None, "error", "no timestamp: fail"),
    ]
    top = 95
    for name, when, hours, kind, verdict in rows:
        raw_text(s, x0 - 14, top + 13, name, size=12.5, weight="700", anchor="end")
        raw_text(s, x0 - 14, top + 29, when, size=12, color="#37474f", anchor="end")
        if hours is None:
            raw_text(s, x0 + 8, top + 20, verdict, size=12.5, weight="700", color=STYLE[kind][2])
            s._use(kind)
        else:
            width = hours * per_hour
            bar(s, x0, top + 2, width, bar_h, kind)
            raw_text(s, x0 + max(width, 4) + 10, top + 22, verdict, size=12.5, weight="700", color=STYLE[kind][2])
        top += 55
    axis_y = top + 5
    s.parts.append(f'<line x1="{x0}" y1="{axis_y}" x2="{x0 + 104 * per_hour}" y2="{axis_y}" stroke="#90a4ae" '
                   f'stroke-width="1.2"/>')
    for hours in (0, 26, 52, 78, 104):
        x = x0 + hours * per_hour
        s.parts.append(f'<line x1="{x}" y1="{axis_y}" x2="{x}" y2="{axis_y + 5}" stroke="#90a4ae" stroke-width="1.2"/>')
        raw_text(s, x, axis_y + 19, f"{hours} h", size=11.5, color="#546e7a", anchor="middle")
    limit_x = x0 + 26 * per_hour
    s.parts.append(f'<line x1="{limit_x}" y1="90" x2="{limit_x}" y2="{axis_y}" stroke="#c62828" stroke-width="1.6" '
                   f'stroke-dasharray="6 4"/>')
    raw_text(s, limit_x + 6, 90, "limit: 26 h", size=12, weight="700", color="#8e1b1b")
    s.text(30, axis_y + 48, ["Gold loaded dim_material half an hour before the run, but its source data was extracted "
                             "104 hours before. A check on the load time would call it fresh.",
                             "So column_name in meta.dq_check is always the source extraction time "
                             "(source_extracted_at), never the Gold load or the model refresh time."],
           size=12, anchor="start", color="#37474f")

    # The steps inside one freshness check
    ft = axis_y + 90
    s.container(30, ft, 1180, 300, "build_freshness_check: one freshness row of meta.dq_check (check 7 or 8)")
    cy = ft + 100
    read = box(s, 45, cy - 42, 200, ["read_target", "reads the table, checks the", "column, applies row_filter"],
               "new", h=84)
    badge(s, 45, read[1], "1")
    age = box(s, 280, cy - 42, 220, ["age_in_hours_column", "newest = max(column_name);", "age = run_at - newest, in hours"],
              "new", h=84)
    badge(s, 280, age[1], "2")
    s.arrow([(245, cy), (278, cy)])
    s.decision(630, cy, 220, 110, ["Is there a newest", "timestamp?"])
    badge(s, 570, cy - 40, "3")
    s.arrow([(500, cy), (518, cy)])
    s.decision(905, cy, 200, 100, ["age >", "max_age_hours?"])
    badge(s, 850, cy - 36, "4")
    s.arrow([(740, cy), (803, cy)], label="yes", label_at=(771, cy))
    stale = box(s, 1045, cy - 52, 160, ["fail", "failed_row_count 1;", "sample key: the", "newest time;",
                                        "measured_value = age"], "error", h=104)
    s.arrow([(1005, cy), (1043, cy)], label="yes", label_at=(1024, cy))
    empty = box(s, 520, cy + 95, 220, ["fail", "empty table or no value:", "\"no <column> value\""], "error", h=74)
    s.arrow([(630, cy + 55), (630, empty[1] - 2)], label="no", label_at=(638, cy + 78), label_anchor="start")
    fresh = box(s, 820, cy + 95, 170, ["pass", "failed_row_count 0;", "measured_value = age"], "ok", h=74)
    s.arrow([(905, cy + 50), (905, fresh[1] - 2)], label="no", label_at=(913, cy + 75), label_anchor="start")
    footer(s, ft + 328, ["Numbers = execution order inside one freshness check. The pipeline runs the freshness checks "
                         "as their own group (step 3), after the quality checks (step 2)."])
    s.h = int(ft + 345)
    s.save(OUT / "07_freshness.svg", auto_legend=True)


# ------------------------------------------------------------------ 08 error versus fail
def draw_error_vs_fail():
    s = Svg(W, 1010, "Error is not fail: every check ends with one result, and the gate counts every problem")
    s.container(30, 60, 760, 920, "run_one_check, for each active control row of the group")
    cx = 220
    build = box(s, 70, 100, 300, ["build_check", "looks up the builder of check_type", "in CHECK_BUILDERS"], "new")
    badge(s, 70, 100, "1")
    s.decision(cx, 270, 260, 110, ["Is check_type one", "of the 7 types?"])
    s.arrow([(cx, bottom(build)), (cx, 270 - 55 - 2)])
    run = box(s, 70, 365, 300, ["check_function(read_table, run_at)", "reads its table or tables, checks the",
                                "configured columns, applies the rule"], "new")
    badge(s, 70, 365, "2")
    s.arrow([(cx, 270 + 55), (cx, run[1] - 2)], label="yes", label_at=(cx + 8, 348), label_anchor="start")
    s.decision(cx, 535, 240, 100, ["Did it raise", "an error?"])
    s.arrow([(cx, bottom(run)), (cx, 535 - 50 - 2)])
    s.decision(cx, 695, 240, 100, ["failed_row_count", "> 0?"])
    s.arrow([(cx, 535 + 50), (cx, 695 - 50 - 2)], label="no", label_at=(cx + 8, 610), label_anchor="start")
    passed = box(s, 95, 790, 250, ["outcome_result: pass", "failed_row_count 0"], "ok")

    error = box(s, 470, 225, 300, ["error_result: error", "status error", "failed_row_count NULL, never 0",
                                   "sample_keys empty", "error_message: the error type and",
                                   "its first line, up to 500 characters", "the next check still runs"], "error",
                h=355)
    s.arrow([(cx + 130, 270), (468, 270)], label="no", label_at=(410, 270))
    s.arrow([(cx + 120, 535), (468, 535)], label="yes", label_at=(405, 535))
    failed = box(s, 470, 650, 300, ["outcome_result: fail", "failed_row_count = rows or groups",
                                    "found; up to 5 sample keys and", "the measured_value"], "error", h=90)
    s.arrow([(cx + 120, 695), (468, 695)], label="yes", label_at=(405, 695))
    s.arrow([(cx, 745), (cx, passed[1] - 2)], label="no", label_at=(cx + 8, 770), label_anchor="start")

    summary = box(s, 70, 880, 690, ["summarise_results (once, after the last check, from the rows read back)",
                                    "problem_count = failed + errors + unrecorded (registered checks with no result row)",
                                    "the gate fails the run when problem_count > 0 in either check group"], "new")
    badge(s, 70, 880, "3")
    s.arrow([(cx, bottom(passed)), (cx, summary[1] - 2)])
    s.arrow([(620, bottom(failed)), (620, summary[1] - 2)])
    s.arrow([(770, 440), (780, 440), (780, mid_y(summary)), (762, mid_y(summary))])

    # The example from the tests
    s.text(820, 78, ["Example from test_dq_runner.py: three"], size=13, anchor="start", bold_first=True)
    s.text(820, 96, ["broken checks between two good ones"], size=13, anchor="start", bold_first=True)
    table_h = s.table(820, 110, [66, 144, 180], [
        ["check_id", "check_name", "status"],
        ["1", ["Customer number", "filled"], ["fail, 1 row"]],
        ["21", ["Table that does", "not exist"], ["error: KeyError,", "table not found"]],
        ["22", ["Misspelt type", "not_nul"], ["error: ValueError,", "unknown check type"]],
        ["23", ["Column AUART that", "does not exist"], ["error: ValueError,", "column not found"]],
        ["4", ["One row per", "billing item"], ["pass, 0 rows"]],
    ], size=12, row_kinds=["error", "error", "error", "error", "ok"])
    y = 110 + table_h + 20
    ex = box(s, 820, y, 390, ["summarise_results on these five", "checks 5, passed 1, failed 1, errors 3",
                              "problem_count = 1 + 3 + 0 = 4"], "ok")
    y = bottom(ex) + 20
    whole = box(s, 820, y, 390, ["The fake data, all 11 checks", "4 pass, 7 fail, 0 error: problem_count 7",
                                 "result of check 9 not written: 8", "either way the run turns red"], "ok")
    y = bottom(whole) + 20
    model = box(s, 820, y, 390, ["sm_monitoring", "Checks Failed counts fail and error,",
                                 "so a broken check never looks passed;", "Pass Rate % = Checks Passed / Checks Run"], "new")
    box(s, 820, bottom(model) + 20, 390, ["Fail when any check found a problem", "the gate of pl_orchestrate_monitoring:",
                                          "problem_count > 0 in the quality run or", "the freshness run; the model is already",
                                          "refreshed, then Log run failed and", "Fail the run turn the run red"], "error")
    footer(s, 1000, ["Numbers = execution order: steps 1 and 2 run for every check, in control-row order; step 3 runs once "
                     "at the end of the notebook run."])
    s.h = 1015
    s.save(OUT / "08_error_vs_fail.svg", auto_legend=True)

if __name__ == "__main__":
    draw_architecture()
    draw_check_run()
    draw_check_types()
    draw_data_model()
    draw_folder_map()
    draw_tests()
    draw_freshness()
    draw_error_vs_fail()
    print("Wrote the SVG files to", OUT)
