"""Draw the diagrams of the near-real-time SAP CDC sample as SVG files.

    python projects/near-real-time-sap-cdc/diagrams/source/diagrams.py
    python tools/diagrams/render_png.py projects/near-real-time-sap-cdc/diagrams/*.svg

Writes, next to this folder:
    00_at_a_glance.svg   the whole pattern in one picture
    01_architecture.svg  the layers, the config database, the pipeline and the run log
    02_cycle.svg         one run of pl_cycle_intraday, step by step
    03_freshness.svg     how the freshness statistics are computed
    04_data_model.svg    every table and view, their columns and how they relate
    05_folder_map.svg    every folder and file, and when it is used
    06_tests.svg         each test module, what it proves and the fake data it uses
    07_change_gate.svg   the Silver and the Gold change gate in detail
    08_gold_hours.svg    how Gold computes the hours, reversals included, on the sample data
    09_sla_measures.svg  the three SLA measures, the verdict and the failed cycles
    10_sla_timeline.svg  the fake evening, night and morning: data age against latency

Colours, rules and the checklist: tools/diagrams/README.md.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools" / "diagrams"))

from html import escape  # noqa: E402

from svgkit import FONT, STYLE, Svg  # noqa: E402

OUT = Path(__file__).resolve().parents[1]
WIDTH = 1240
RED = "#c62828"


# ------------------------------------------------------------------ small helpers

def panel(s, x, y, w, h, title):
    """A solid light panel for a loop or a condition inside the pipeline frame, with its title top left."""
    s.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="#f1f4f6" '
                   f'stroke="#b0bec5" stroke-width="1.2"/>')
    s.text(x + 14, y + 20, [title], size=12, color="#455a64", anchor="start", bold_first=True)


def note(s, x, y, lines, size=12.5):
    """Plain explanation lines, left aligned."""
    s.text(x, y, lines, size=size, color="#37474f", anchor="start")


def caption(s, x, y, text):
    """A bold caption above a table."""
    s.text(x, y, [text], size=12.5, color="#37474f", anchor="start", bold_first=True)


# ------------------------------------------------------------------ 01 architecture

def draw_architecture():
    s = Svg(WIDTH, 930, "Near-real-time SAP data: from change data capture to the report")

    # Main column: the data flow, layer by layer
    x, w = 260, 360
    cx = x + w / 2
    s.box(x, 60, w, 76, ["SAP tables", "AFRU, AFKO, AFPO, AFVC, AFVV, CRHD:", "orders, operations, confirmations"],
          kind="existing", size=12.5)
    s.arrow([(cx, 136), (cx, 168)])
    s.box(x, 170, w, 76, ["Change data capture", "one extraction and one change log per table,", "lands in Bronze through Open Mirroring"],
          kind="existing", size=12.5)
    s.arrow([(cx, 246), (cx, 278)])
    s.db(x, 280, w, 90, ["Bronze: mirrored database", "one Delta table per SAP table,", "upsert by key, every source column"],
         kind="existing", size=12.5)
    s.arrow([(cx, 370), (cx, 414)], label="shortcut, no copy", label_at=(cx + 10, 394), label_anchor="start")
    s.db(x, 416, w, 90, ["lh_silver (Silver)", "one materialized lake view per table,", "only renames columns from the column map"],
         kind="new", size=12.5)
    s.arrow([(cx, 506), (cx, 548)])
    s.db(x, 550, w, 90, ["lh_gold (Gold)", "fact_workcentre_day: day x plant x work centre,", "actual, planned and target hours"],
         kind="new", size=12.5)
    s.arrow([(cx, 640), (cx, 684)], label="Direct Lake", label_at=(cx + 10, 667), label_anchor="start")
    s.box(x, 686, w, 76, ["sm_production_hours", "semantic model: Actual Hours, Planned Hours,", "Actual vs Plan %"],
          kind="new", size=12.5)
    s.arrow([(cx, 762), (cx, 794)])
    s.box(x, 796, w, 60, ["Production hours report", "built on the model, not part of this sample"], kind="ok", size=12.5)

    # Left: the targets workbook feeds Gold
    s.box(30, 556, 190, 72, ["Targets workbook", "hours per weekday,", "landed raw in lh_bronze"], kind="existing", size=12)
    s.arrow([(220, 592), (258, 592)])

    # Right: config, the pipeline and what it records
    s.db(860, 140, 340, 118, ["sqldb_meta", "driver table: the tables of the load group,", "their Bronze version and the version",
                              "consumed; column map: SAP to Silver names"], kind="new", size=12)
    s.box(740, 420, 460, 230, ["pl_cycle_intraday", "runs every 12 minutes, one run at a time;",
                               "refreshes a Silver view only when its",
                               "Bronze table changed, and rebuilds Gold",
                               "only when Silver changed (see 02_cycle)"], kind="new", size=12.5)
    s.arrow([(1030, 258), (1030, 418)], dashed=True, label="tables, versions, column map",
            label_at=(1040, 340), label_anchor="start")
    s.arrow([(620, 325), (800, 325), (800, 418)], dashed=True, label="Delta version", label_at=(710, 325))
    s.arrow([(740, 458), (622, 458)], dashed=True, label="refreshes", label_at=(681, 458))
    s.arrow([(740, 592), (622, 592)], dashed=True, label="rebuilds", label_at=(681, 592))

    s.db(740, 688, 460, 90, ["Cycle run log", "one row per object and cycle: refreshed,", "skipped or failed, with the reason and time"],
         kind="changed", size=12.5)
    s.arrow([(970, 650), (970, 686)], dashed=True, label="writes", label_at=(980, 671), label_anchor="start")
    s.box(740, 806, 460, 56, ["Freshness views", "median and max gap between Gold refreshes (see 03_freshness)"], kind="new", size=12.5)
    s.arrow([(970, 778), (970, 804)])

    note(s, 30, 900, ["Solid arrows: data flow.  Dashed arrows: what the pipeline reads, refreshes or writes."])
    s.save(str(OUT / "01_architecture.svg"), auto_legend=True)


# ------------------------------------------------------------------ 02 cycle

def gate_row(s, cy, question, no_box, yes_box, ok_box, fail_box):
    """One change gate: a decision, its 'no' log box on the left, its 'yes' work box on the right,
    and under the work box a success log box and a red failure log box."""
    s.decision(520, cy, 290, 120, question)
    # no: the skipped row
    s.box(60, cy - 38, 270, 76, no_box, kind="new", size=12)
    s.arrow([(375, cy), (332, cy)], label="no", label_at=(354, cy))
    # yes: the refresh
    s.box(730, cy - 42, 460, 84, yes_box, kind="new", size=12)
    s.arrow([(665, cy), (728, cy)], label="yes", label_at=(696, cy))
    # under the refresh: success or failure
    top = cy + 42
    s.box(730, top + 50, 240, 76, ok_box, kind="new", size=12)
    s.box(990, top + 50, 200, 76, fail_box, kind="error", size=12)
    s.arrow([(850, top), (850, top + 48)], label="succeeded", label_at=(858, top + 30), label_anchor="start")
    s.arrow([(1090, top), (1090, top + 48)], label="failed", label_at=(1098, top + 30), label_anchor="start",
            color=RED)


def draw_cycle():
    s = Svg(WIDTH, 1500, "One run of pl_cycle_intraday: a change gate at every layer, one health gate at the end")
    s.container(30, 52, 1180, 1366, "pl_cycle_intraday: every 12 minutes, one run at a time")
    sx, sw = 360, 320  # the spine of the pipeline
    cx = sx + sw / 2

    s.box(sx, 90, sw, 72, ["1. lkp_cycle_tables", "reads the tables of the load group", "from the driver table"],
          kind="new", size=12.5)
    s.arrow([(cx, 162), (cx, 188)])
    s.box(sx, 190, sw, 72, ["2. nb_read_bronze_versions", "latest Delta version of each table,", "read from its log; -1 if unreadable"],
          kind="new", size=12.5)
    # Steps 3 to 3b: once per table (the panel first, so the arrow is drawn over it)
    panel(s, 45, 318, 1150, 312, "fe_silver_views (for each table, 4 tables at a time): steps 3 to 3b")
    s.arrow([(cx, 262), (cx, 388)])
    gate_row(s, 450,
             ["3. if_bronze_changed", "Bronze version greater", "than the version consumed?"],
             ["sp_log_silver_skipped", "logs skipped, or failed when", "the version is -1"],
             ["3a. lkp_column_map, nb_refresh_silver_view", "creates the rename-only view if it is missing,",
              "then refreshes it"],
             ["3b. sp_mark_silver_refreshed", "stores the version consumed,", "logs refreshed"],
             ["sp_log_silver_failed", "logs failed with", "the error message"])
    s.arrow([(cx, 630), (cx, 676)], label="when every table is done, failed or not",
            label_at=(cx + 10, 656), label_anchor="start")

    s.box(sx, 678, sw, 72, ["4. lkp_gold_gate", "reads when Silver last changed and", "what the last Gold refresh used"],
          kind="new", size=12.5)
    # Steps 5 to 5b: the Gold gate, once per run
    panel(s, 45, 798, 1150, 312, "Gold gate (once per run): steps 5 to 5b")
    s.arrow([(cx, 750), (cx, 838)])
    gate_row(s, 900,
             ["5. if_silver_changed", "Silver changed since the", "last Gold refresh?"],
             ["sp_log_gold_skipped", "logs skipped:", "no Silver change"],
             ["5a. nb_refresh_gold_workcentre", "rebuilds fact_workcentre_day:", "day x plant x work centre"],
             ["5b. sp_log_gold", "logs refreshed with the", "Silver state it used"],
             ["sp_log_gold_failed", "logs failed with", "the error message"])
    s.arrow([(cx, 1110), (cx, 1136)], label="when Gold is done, failed or not",
            label_at=(cx + 10, 1126), label_anchor="start")

    s.box(sx, 1138, sw, 56, ["6. lkp_cycle_log", "this run's rows from the cycle run log"], kind="new", size=12.5)
    s.arrow([(cx, 1194), (cx, 1214)])
    s.box(sx, 1216, sw, 56, ["7. nb_check_cycle_health", "expected objects against the rows logged"],
          kind="new", size=12.5)
    # Step 8 sits beside step 7: yes = the red failure, no = the green end
    s.arrow([(sx + sw, 1244), (738, 1244)])
    s.decision(860, 1244, 240, 120, ["8. if_cycle_unhealthy", "an object failed or", "never reported?"])
    s.box(1020, 1206, 170, 76, ["fail_cycle_unhealthy", "fails the run, naming", "each table and its reason"],
          kind="error", size=12)
    s.arrow([(980, 1244), (1018, 1244)], label="yes", label_at=(999, 1244), color=RED)
    s.box(740, 1340, 240, 56, ["Run succeeded", "every object refreshed or skipped"], kind="ok", size=12)
    s.arrow([(860, 1304), (860, 1338)], label="no", label_at=(870, 1326), label_anchor="start")

    note(s, 30, 1446, ["Numbers 1 to 8 are the execution order; 3a and 3b run after 3, 5a and 5b after 5.",
                       "A failed table is logged and the run goes on; only step 8 turns the run red, naming each table and its reason."])
    s.save(str(OUT / "02_cycle.svg"), auto_legend=True)


# ------------------------------------------------------------------ 03 freshness

LOG_ROWS = [
    ("run-01", "refreshed", "06:02:30"), ("run-02", "refreshed", "06:14:00"), ("run-03", "refreshed", "06:26:30"),
    ("run-04", "skipped", "06:38:00"), ("run-05", "refreshed", "06:50:30"), ("run-06", "refreshed", "07:02:00"),
    ("run-07", "refreshed", "07:14:30"), ("run-08", "refreshed", "07:26:00"), ("run-09", "refreshed", "07:38:30"),
    ("run-10", "skipped", "07:50:00"), ("run-11", "skipped", "08:02:30"), ("run-12", "refreshed", "08:14:00"),
]
LIMIT_MINUTES = 20


def to_minutes(clock):
    hours, minutes, seconds = (int(part) for part in clock.split(":"))
    return hours * 60 + minutes + seconds / 60.0


def gap_rows():
    """(start, end, gap) for each window between two refreshes, as the freshness views compute it."""
    times = [clock for _, status, clock in LOG_ROWS if status == "refreshed"]
    return [(start, end, to_minutes(end) - to_minutes(start)) for start, end in zip(times, times[1:])]


def draw_freshness():
    s = Svg(WIDTH, 760, "Delivery cadence: how often Gold really refreshed, and the windows over 20 minutes")

    # 1. What the run log records
    s.db(30, 56, 350, 122, ["1. Cycle run log", "one row per object and cycle, never updated:",
                            "object, status (refreshed, skipped or failed),", "reason, source state, time logged (UTC)"],
         kind="changed", size=12)
    caption(s, 30, 200, "Example: the Gold rows of 12 cycles")
    log_table = [["cycle", "status", "logged at"]] + [[c, st, t] for c, st, t in LOG_ROWS]
    s.table(30, 212, [100, 130, 120], log_table, size=12, pad=6)

    # 2. Keep the real refreshes, 3. the gaps
    s.box(440, 60, 360, 110, ["2. Real Gold refreshes only", "status refreshed, last 24 hours;",
                              "a skipped or failed cycle is not a refresh,", "so it makes the next gap longer"],
          kind="new", size=12)
    s.arrow([(380, 115), (438, 115)])
    s.arrow([(620, 170), (620, 198)])
    s.box(440, 200, 360, 76, ["3. Gap between two refreshes", "minutes from one refresh to the next;",
                              "9 refreshes give 8 windows"], kind="new", size=12)
    gaps = gap_rows()
    gap_table = [["window start", "window end", "gap (minutes)"]] + [[a, b, f"{g:.1f}"] for a, b, g in gaps]
    kinds = ["error" if g > LIMIT_MINUTES else "plain" for _, _, g in gaps]
    s.arrow([(620, 276), (620, 310)])
    s.table(440, 312, [120, 120, 120], gap_table, size=12, row_kinds=kinds, pad=6)

    # 4. The summary, 5. the breaches
    values = sorted(g for _, _, g in gaps)
    middle = len(values) // 2
    median = (values[middle - 1] + values[middle]) / 2 if len(values) % 2 == 0 else values[middle]
    over = [row for row in gaps if row[2] > LIMIT_MINUTES]
    s.box(860, 312, 350, 128, ["4. Summary of the windows",
                               f"windows: {len(gaps)}",
                               f"median gap: {median:.1f} minutes (the usual case)",
                               f"max gap: {max(values):.1f} minutes (the worst case)",
                               f"windows over {LIMIT_MINUTES} minutes: {len(over)}"], kind="ok", size=12.5)
    s.arrow([(800, 376), (858, 376)])
    breach_lines = ["5. Breaches: each window over 20 minutes"] + [
        f"{a} to {b}: {g:.1f} minutes" for a, b, g in over]
    s.box(860, 480, 350, 84, breach_lines, kind="error", size=12.5)
    s.arrow([(800, 522), (858, 522)])

    note(s, 860, 600, ["Why both numbers: a good median can hide",
                       "one long gap, so the max is reported next to it.",
                       "Here both breaches follow skipped cycles:",
                       "no new SAP data, so no Gold refresh."])

    note(s, 30, 700, ["Numbers 1 to 5 are the order of the computation. The SQL freshness views compute it over the last 24 hours;",
                      "freshness_summary in nb_check_cycle_health computes the same in Python, and the tests check it on this log."])
    s.save(str(OUT / "03_freshness.svg"), auto_legend=True)


# ------------------------------------------------------------------ helpers of the newer diagrams

def text_width(text, size, bold):
    """Rough width of a text in pixels, a little generous on purpose. Example: text_width("main", 12.5, True) -> 30."""
    return len(text) * size * (0.6 if bold else 0.55)


def warn_wide(text, width, size, bold, name):
    """Print a warning when a text is wider than the room it has."""
    if text_width(text, size, bold) > width:
        print("WARNING %s: too wide: %s" % (name, text))


def text_line(s, x, y, text, size=12, weight=400, color="#263238", anchor="start"):
    """One line of text, left aligned by default."""
    s.parts.append(
        f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="{FONT}" font-size="{size}" '
        f'font-weight="{weight}" fill="{color}">{escape(text)}</text>')


def card(s, x, y, w, h, lines, kind="new", size=12, step=None):
    """A box whose first line (the item's name) is bold; a line that starts with '*' is bold too.
    step = a number in a dark circle on the top-left corner (execution order)."""
    s.box(x, y, w, h, [], kind=kind)
    _, _, color = STYLE[kind]
    line_h = size + 5
    top = y + (h - len(lines) * line_h) / 2 + size - 1
    for i, line in enumerate(lines):
        bold = i == 0 or line.startswith("*")
        text = line.lstrip("*")
        text_line(s, x + w / 2, top + i * line_h, text, size, 700 if bold else 400, color, "middle")
        warn_wide(text, w - 14, size, bold, lines[0])
    if len(lines) * line_h > h - 8:
        print("WARNING %s: too many lines for the height" % lines[0])
    if step is not None:
        badge(s, x, y, step)
    return (x, y, w, h)


def badge(s, x, y, number):
    """The step number in a dark circle, on the top-left corner of a box."""
    s.parts.append(f'<circle cx="{x + 3}" cy="{y + 3}" r="12" fill="#37474f" stroke="#ffffff" stroke-width="1.5"/>')
    text_line(s, x + 3, y + 7.5, str(number), 12, 700, "#ffffff", "middle")


def list_card(s, x, y, w, h, title, items, kind="ok", size=12):
    """A box with a bold title and left-aligned lines; a line that starts with '- ' gets a bullet,
    any other line continues the bullet above it."""
    s.box(x, y, w, h, [], kind=kind)
    _, _, color = STYLE[kind]
    line_h = size + 5.5
    top = y + (h - (1 + len(items)) * line_h) / 2 + size
    text_line(s, x + 14, top, title, size + 0.5, 700, color)
    warn_wide(title, w - 28, size + 0.5, True, title)
    for i, item in enumerate(items):
        base = top + (i + 1) * line_h
        if item.startswith("- "):
            text_line(s, x + 16, base, "•", size, 700, color)
            item = item[2:]
        text_line(s, x + 28, base, item.strip(), size, 400, color)
        warn_wide(item.strip(), w - 40, size, False, title)
    return (x, y, w, h)


def entity(s, x, y, w, name, purpose, columns, kind="new", name_w=130, size=12):
    """A table drawn as a box: its exact name (bold), what it is for, a rule, then one line per column.
    columns = list of (column name, what it holds)."""
    line_h = size + 6
    rule_y = y + 8 + size + len(purpose) * line_h + 9
    h = rule_y - y + 4 + size + (len(columns) - 1) * line_h + 10
    s.box(x, y, w, h, [], kind=kind)
    _, stroke, color = STYLE[kind]
    top = y + 8 + size
    text_line(s, x + w / 2, top, name, size + 0.5, 700, color, "middle")
    warn_wide(name, w - 14, size + 0.5, True, name)
    for i, line in enumerate(purpose):
        text_line(s, x + w / 2, top + (i + 1) * line_h, line, size, 400, color, "middle")
        warn_wide(line, w - 14, size, False, name)
    s.parts.append(f'<line x1="{x + 8}" y1="{rule_y}" x2="{x + w - 8}" y2="{rule_y}" stroke="{stroke}" '
                   f'stroke-width="1"/>')
    for j, (column, note) in enumerate(columns):
        base = rule_y + 4 + size + j * line_h
        text_line(s, x + 12, base, column, size, 600, color)
        text_line(s, x + 12 + name_w, base, note, size, 400, color)
        warn_wide(column, name_w - 6, size, True, name)
        warn_wide(note, w - 24 - name_w, size, False, name)
    return (x, y, w, h)


FOLDER_COLUMNS = (16, 340, 880)  # x offsets inside a folder box: name, what it is, when it is used


def folder_box(s, x, y, w, folder, purpose, rows, kind="new"):
    """One folder: its name and purpose, then one line per file: name, what it is, when it is used.
    Returns the height of the box."""
    line_h = 21
    head = 32
    h = head + len(rows) * line_h + 8
    s.box(x, y, w, h, [], kind=kind)
    _, stroke, color = STYLE[kind]
    text_line(s, x + 16, y + 22, folder, 13.5, 700, color)
    text_line(s, x + 16 + text_width(folder, 13.5, True) + 10, y + 22, purpose, 12.5, 400, color)
    s.parts.append(f'<line x1="{x + 8}" y1="{y + head}" x2="{x + w - 8}" y2="{y + head}" stroke="{stroke}" '
                   f'stroke-width="1"/>')
    widths = (FOLDER_COLUMNS[1] - FOLDER_COLUMNS[0] - 10, FOLDER_COLUMNS[2] - FOLDER_COLUMNS[1] - 10,
              w - FOLDER_COLUMNS[2] - 10)
    for i, row in enumerate(rows):
        base = y + head + 16 + i * line_h
        for c, cell in enumerate(row):
            text_line(s, x + FOLDER_COLUMNS[c], base, cell, 12, 600 if c == 0 else 400, color)
            warn_wide(cell, widths[c], 12, c == 0, folder)
    return h


def save_with_notes(s, name, notes, height):
    """Set the height, write the note lines above the legend, save."""
    s.h = int(height)
    y = s.h + 4
    for line in notes:
        note(s, 30, y, [line], size=12)
        y += 18
    s.h = int(y - 6)
    s.save(str(OUT / name), auto_legend=True)


# ------------------------------------------------------------------ 00 at a glance

def draw_at_a_glance():
    s = Svg(WIDTH, 560, "At a glance: SAP changes reach the report through a gate at every layer")
    cy = 155
    card(s, 30, 110, 125, 90, ["SAP tables", "AFRU, AFKO,", "AFPO, AFVC,", "AFVV, CRHD"], kind="existing")
    s.arrow([(155, cy), (178, cy)])
    s.db(180, 103, 130, 104, ["Bronze", "mirrored database", "fed by change", "data capture"], kind="existing", size=12)
    s.container(325, 52, 710, 515, "pl_cycle_intraday: every 12 minutes, one run at a time")

    s.decision(420, cy, 150, 110, ["1. Bronze", "version moved?"])
    s.arrow([(310, cy), (343, cy)])
    card(s, 520, 110, 140, 90, ["lh_silver", "2. refresh the", "rename-only view"])
    s.arrow([(495, cy), (518, cy)], label="yes", label_at=(507, cy - 2))
    s.decision(760, cy, 150, 110, ["3. Silver changed", "since last Gold?"])
    s.arrow([(660, cy), (683, cy)])
    card(s, 860, 110, 160, 90, ["lh_gold", "4. rebuild", "fact_workcentre_day"])
    s.arrow([(835, cy), (858, cy)], label="yes", label_at=(847, cy - 2))
    card(s, 1055, 110, 155, 90, ["sm_production_hours", "Direct Lake model", "and the report"], kind="ok")
    s.arrow([(1020, cy), (1053, cy)])

    # The "no" ways: log a skip
    card(s, 345, 250, 150, 62, ["Logs skipped", "no Bronze change;", "failed if unreadable"])
    s.arrow([(420, 210), (420, 248)], label="no", label_at=(428, 233), label_anchor="start")
    card(s, 685, 250, 150, 62, ["Logs skipped", "no Silver change"])
    s.arrow([(760, 210), (760, 248)], label="no", label_at=(768, 233), label_anchor="start")

    # Every object writes one log row
    s.db(345, 345, 675, 66, ["meta.run_log", "one row per object and cycle: refreshed, skipped or failed, with the real reason"],
         kind="changed", size=12)
    s.arrow([(420, 312), (420, 343)])
    s.arrow([(760, 312), (760, 343)])
    s.arrow([(590, 200), (590, 343)], label=["refreshed", "or failed"], label_at=(598, 268), label_anchor="start")
    s.arrow([(940, 200), (940, 343)], label=["refreshed", "or failed"], label_at=(948, 268), label_anchor="start")
    card(s, 1055, 330, 155, 96, ["SLA reading", "T-SQL views on", "the log rows only:", "no Spark"])
    s.arrow([(1020, 378), (1053, 378)])

    # One health gate closes the run
    s.decision(682, 495, 270, 96, ["5. every object reported,", "none failed?"])
    s.arrow([(682, 411), (682, 445)])
    card(s, 845, 465, 170, 60, ["Run succeeded", "green"], kind="ok")
    s.arrow([(817, 495), (843, 495)], label="yes", label_at=(830, 489))
    card(s, 345, 460, 165, 70, ["Run failed", "names each table", "and its reason"], kind="error")
    s.arrow([(547, 495), (512, 495)], label="no", label_at=(530, 489), color=RED)

    save_with_notes(s, "00_at_a_glance.svg", [
        "Numbers 1 to 5 are the execution order; 1 and 2 run once per table, 4 tables at a time. "
        "Dashed frame = what pl_cycle_intraday runs.",
        "A quiet cycle costs a lookup, not a Spark job. A failed table is logged and the run goes on; "
        "only step 5 turns the run red.",
        "The SLA reading (09_sla_measures) times only the cycles that carried new data, and reads small log tables, "
        "not the data."], 585)


# ------------------------------------------------------------------ 04 data model

def draw_data_model():
    s = Svg(WIDTH, 1330, "Data model: the driver table, the run log, the layers and the model")

    # Panel A: sqldb_meta
    panel(s, 30, 52, 1180, 500, "sqldb_meta: control tables, run log and the views the pipeline reads (sql/01 to 05)")
    load_table = entity(s, 45, 85, 420, "meta.load_table", [
        "one row per SAP table and Silver view; unique:", "load_group + source_system + sap_table"], [
        ("load_table_id", "identity key"),
        ("load_group", "production_hours_intraday"),
        ("source_system", "SYS_A"),
        ("sap_table", "AFRU ... CRHD (6 rows)"),
        ("key_columns", "MANDT,RUECK,RMZHL for AFRU"),
        ("silver_view", "sap.afru: the view it feeds"),
        ("load_type", "INIT or INCREMENTAL"),
        ("status", "Running, Loaded, Error or NULL"),
        ("status_reason", "text of the last status"),
        ("bronze_version", "Bronze version last stored"),
        ("silver_version_consumed", "Bronze version Silver read last"),
        ("silver_refreshed_at", "when Silver was last refreshed"),
        ("updated_at", "last change of the row (UTC)"),
    ], name_w=180)
    column_map = entity(s, 545, 85, 280, "meta.column_map", [
        "the rename list behind", "every Silver view"], [
        ("sap_table", "key part 1: AFRU"),
        ("column_order", "position in the view"),
        ("source_column", "key part 2: RUECK"),
        ("silver_column", "confirmation_number"),
    ], name_w=110)
    s.arrow([(545, 170), (467, 170)], label="sap_table", label_at=(506, 170))
    run_log = entity(s, 865, 85, 330, "meta.run_log", [
        "append-only: one row per object", "and cycle, never updated"], [
        ("run_log_id", "identity key"),
        ("cycle_id", "the pipeline run ID"),
        ("load_group", "production_hours_intraday"),
        ("object_name", "a Silver view or the Gold fact"),
        ("status", "refreshed, skipped or failed"),
        ("reason", "e.g. no Bronze change"),
        ("source_marker", "Bronze version or Silver time"),
        ("logged_at", "when it was written (UTC)"),
        ("data_as_of", "Gold rows: data as of (05)"),
        ("content_value", "Gold rows: fact checksum"),
    ], kind="changed", name_w=110)
    s.arrow([(865, 285), (467, 285)], label="object_name = silver_view", label_at=(666, 285))

    # The views
    vy = 440
    card(s, 45, vy, 420, 90, ["meta.v_cycle_tables", "step 1: sap_table, silver_view and",
                              "silver_version_consumed (-1 when never);", "leaves out the INIT + Running tables"], size=12)
    s.arrow([(255, load_table[1] + load_table[3]), (255, vy - 2)])
    card(s, 545, vy, 280, 90, ["meta.v_gold_gate", "step 4: source_marker, last_marker",
                               "and input_changed (0 or 1)", "per load group (see 07)"], size=12)
    s.arrow([(467, 372), (685, 372), (685, vy - 2)], label="silver_refreshed_at", label_at=(570, 372))
    s.arrow([(940, run_log[1] + run_log[3]), (940, 405), (760, 405), (760, vy - 2)],
            label="Gold rows, refreshed", label_at=(850, 405))
    card(s, 865, vy, 330, 90, ["meta.v_gold_refresh_gaps", "+ v_freshness_summary, v_freshness_breaches:",
                               "gaps between Gold refreshes (24 hours),", "median, max, windows over 20 minutes"],
         size=12)
    s.arrow([(1110, run_log[1] + run_log[3]), (1110, vy - 2)])

    # Panel B: the lakehouses and the model
    py = 590
    panel(s, 30, py, 1180, 720, "Lakehouses and the model: from Bronze to the report")
    s.db(45, py + 40, 230, 160, ["Bronze: mirrored tables", "AFRU, AFKO, AFPO, AFVC,", "AFVV, CRHD: every SAP",
                                 "column, upsert by key;", "Silver reads them through", "shortcuts: no copy"],
         kind="existing", size=12)
    afru = entity(s, 300, py + 40, 320, "lh_silver.sap.afru", [
        "rename-only view of AFRU, from the", "meta.column_map rows (04_silver_mlv.sql)"], [
        ("confirmation_number", "RUECK, key part 1"),
        ("confirmation_counter", "RMZHL, key part 2"),
        ("order_number", "AUFNR"),
        ("operation_number", "VORNR"),
        ("work_centre", "ARBPL"),
        ("plant", "WERKS"),
        ("actual_work", "ISM01"),
        ("actual_work_unit", "ILE01: H or MIN"),
        ("posting_date", "BUDAT: counts here"),
        ("entry_date", "ERSDA: not used"),
        ("reversal_flag", "STOKZ: not used"),
        ("reversed_counter", "STZHL: set = reversal"),
    ], name_w=160)
    s.arrow([(275, py + 120), (298, py + 120)])
    operations = entity(s, 645, py + 40, 315, "lh_silver.sap.operations", [
        "stands in for the Silver join of", "AFKO, AFVC, AFVV and CRHD"], [
        ("order_number", "AUFNR"),
        ("operation_number", "VORNR"),
        ("work_centre", "ARBPL"),
        ("plant", "WERKS"),
        ("standard_value", "AFVV.VGW03"),
        ("standard_value_unit", "AFVV.VGE03"),
        ("operation_quantity", "AFVV.MGVRG"),
        ("base_quantity", "BMSCH: 0 read as 1"),
        ("scheduled_start_date", "FSAVD: plan day"),
    ], name_w=160)
    targets = entity(s, 985, py + 40, 210, "workcentre_targets", [
        "in lh_bronze.data_exchange,", "landed raw from the workbook"], [
        ("Plant", "PL01"),
        ("WorkCentre", "ASM01"),
        ("Mon ... Sun", "hours; blank"),
        ("", "= no target"),
    ], name_w=85)

    # Gold fact, the dimensions and the model
    fy = py + 400
    fact = entity(s, 645, fy, 550, "lh_gold.gold.fact_workcentre_day", [
        "one row per production day x plant x work centre that has actual or planned hours"], [
        ("production_day", "posting day, or scheduled start day for the plan"),
        ("plant", "PL01"),
        ("work_centre", "ASM01"),
        ("work_centre_key", "plant|work_centre: PL01|ASM01"),
        ("actual_hours", "confirmed hours; reversals count negative"),
        ("planned_hours", "standard value x quantity / base quantity"),
        ("target_hours", "for the day's weekday; 0 when there is none"),
    ], name_w=140)
    s.arrow([(460, afru[1] + afru[3]), (460, fy - 25), (700, fy - 25), (700, fy - 2)],
            label="actual hours", label_at=(560, fy - 25))
    s.arrow([(800, operations[1] + operations[3]), (800, fy - 2)], label="planned hours",
            label_at=(810, fy - 18), label_anchor="start")
    s.arrow([(1090, targets[1] + targets[3]), (1090, fy - 2)], label="target hours",
            label_at=(1100, fy - 18), label_anchor="start")
    dim_date = entity(s, 45, fy, 330, "gold.dim_date", ["one row per calendar day (not built here)"], [
        ("date", "key"),
        ("year", "2026"),
        ("month_name", "sorted by month_number"),
        ("month_number", "hidden"),
        ("weekday", "Mon ... Sun"),
    ], kind="existing", name_w=115)
    dim_wc = entity(s, 45, fy + 165, 330, "gold.dim_work_centre", ["one row per plant and work centre (not built here)"], [
        ("work_centre_key", "key, hidden: PL01|ASM01"),
        ("plant", "PL01"),
        ("work_centre", "ASM01"),
        ("work_centre_name", "the readable name"),
    ], kind="existing", name_w=125)
    s.arrow([(645, fy + 60), (377, fy + 60)], label="production_day = date", label_at=(511, fy + 60))
    s.arrow([(645, fy + 175), (510, fy + 175), (510, fy + 215), (377, fy + 215)],
            label="work_centre_key", label_at=(578, fy + 175))
    card(s, 645, fact[1] + fact[3] + 22, 550, 72, [
        "sm_production_hours", "Direct Lake model on the fact and the two dimensions; Actual Hours, Planned Hours",
        "and Actual vs Plan % = DIVIDE (blank when nothing was planned)"], size=12)
    s.arrow([(920, fact[1] + fact[3]), (920, fact[1] + fact[3] + 20)])

    save_with_notes(s, "04_data_model.svg", [
        "Grey panels = where the tables live. Bold column = column name; next to it, what it holds and the SAP field "
        "(AFRU, AFVV) it comes from.",
        "Arrows between tables = how they relate (the column they share); arrows into Gold = what each source adds."],
        1326)


# ------------------------------------------------------------------ 05 folder map

def draw_folder_map():
    s = Svg(WIDTH, 1100, "Folder map: every folder and file, and when it is used")
    phases = [
        (["Set-up, once", "sql/01 to 05 in sqldb_meta"], "new"),
        (["Every 12 minutes", "pl_cycle_intraday: steps 1 to 8"], "new"),
        (["Any time", "SLA views, model, report"], "new"),
        (["On a laptop", "pytest with the data/ files"], "new"),
    ]
    for i, (lines, kind) in enumerate(phases):
        x = 30 + i * 300
        card(s, x, 55, 280, 56, lines, kind=kind)
        if i in (1, 2):
            s.arrow([(x - 20, 83), (x - 2, 83)])

    y = 150
    for offset, title in zip(FOLDER_COLUMNS, ("Folder / file", "What it is", "When it is used")):
        text_line(s, 30 + offset, y, title, 12.5, 700, "#455a64")
    groups = [
        ("fabric/", "the Fabric items, in git format", [
            ("pl_cycle_intraday.DataPipeline/", "the cycle: lookups, Silver gate per table, Gold gate, health, Fail",
             "steps 1 to 8, every 12 minutes"),
            ("nb_read_bronze_versions.Notebook/", "latest Delta version per mirrored table, pure Python", "step 2"),
            ("nb_refresh_silver_view.Notebook/", "creates the rename-only view if missing, then refreshes it",
             "step 3a"),
            ("nb_refresh_gold_workcentre.Notebook/", "the change gate, the Gold logic, the log row it returns",
             "step 5a"),
            ("nb_check_cycle_health.Notebook/", "cycle health; the freshness statistics in Python", "step 7"),
            ("sm_production_hours.SemanticModel/", "Direct Lake model in TMDL: 1 fact, 2 dimensions, 3 measures",
             "reads Gold after step 5a"),
        ]),
        ("sql/", "T-SQL of sqldb_meta, and the Silver view in Spark SQL", [
            ("01_meta_load_table.sql", "driver table + 6 seed rows, column map table, v_cycle_tables",
             "set-up; read at steps 1 and 3a"),
            ("02_meta_run_log.sql", "run log, usp_log_run, usp_mark_silver_refreshed, v_gold_gate",
             "set-up; used at steps 3 to 6"),
            ("03_freshness_views.sql", "gaps between Gold refreshes, median / max, windows over 20 minutes",
             "set-up; read any time"),
            ("04_silver_mlv.sql", "the rename-only view of AFRU (lh_silver)", "the text step 3a creates"),
            ("05_sla_measures.sql", "cycle log, Gold stamp, the SLA views: latency, data age, failed cycles",
             "set-up; written every run, read any time"),
        ]),
        ("sla/", "the SLA reading in plain Python, for the tests", [
            ("sla_measures.py", "the logic of 05_sla_measures.sql: latency, data age, cadence, failed cycles",
             "on a laptop (pytest)"),
        ]),
        ("data/", "small SAP-shaped CSV files, read only by the tests", [
            ("afru.csv", "10 confirmations: reversals, a late posting, a duplicate", "tests: Gold"),
            ("operations.csv", "6 operations, for the Silver join of AFKO, AFVC, AFVV, CRHD", "tests: Gold"),
            ("targets.csv", "target hours per weekday; Sat and Sun blank", "tests: Gold"),
            ("column_map.csv", "the meta.column_map rows of AFRU and OPERATIONS", "tests: Silver, Gold"),
            ("run_log_sample.csv", "12 cycles of log rows: skips, a failure, a missing row", "tests: health, freshness"),
            ("run_log_sla.csv", "Gold rows of 52 cycles: evening, a night with no postings, morning", "tests: SLA"),
            ("cycle_run_sla.csv", "the cycle log of the same 54 runs: 1 failed, 1 never finished", "tests: SLA"),
        ]),
        ("tests/", "pytest, local Spark except the SLA module (see 06_tests)", [
            ("conftest.py", "loads the notebooks; reads the CSVs as text; renames them like Silver",
             "on a laptop (pytest)"),
            ("test_nrt_*.py (6 modules)", "change gate, cycle health, Gold, freshness, Silver definition, SLA",
             "on a laptop (pytest)"),
        ]),
    ]
    y += 12
    for folder, purpose, rows in groups:
        y += folder_box(s, 30, y, 1180, folder, purpose, rows) + 12
    y += folder_box(s, 30, y, 1180, "documentation", "read by people, never by a run", [
        ("README.md", "this project explained, diagram by diagram", "-"),
        ("diagram.md", "the cycle as a Mermaid chart", "-"),
        ("diagrams/", "these pictures; source/diagrams.py draws them", "-"),
    ], kind="plain") + 12
    save_with_notes(s, "05_folder_map.svg", [
        "Step numbers = the execution order of 02_cycle (1 to 8; 3a and 3b after 3, 5a and 5b after 5). "
        "White = documentation, never used by a run."], y + 6)


# ------------------------------------------------------------------ 06 tests

def draw_tests():
    s = Svg(WIDTH, 1200, "Tests: each module, what it proves and the fake data it uses")
    for x, title in ((30, "Fake data it uses"), (400, "Test module"), (690, "What it proves")):
        text_line(s, x, 72, title, 13, 700, "#455a64")
    rows = [
        ("Fakes and markers",
         ["- Recorder: a fake refresh that counts", "  its calls and can fail on purpose",
          "- markers: Delta versions and times", "- fake _delta_log file listings"],
         ["test_nrt_change_gate.py", "nb_refresh_gold_workcentre,", "nb_read_bronze_versions"],
         "The change gate skips, runs and says why",
         ["- skips when the marker did not move; runs when it moved",
          "- runs on the first run; never on an unknown source state",
          "- Gold: a skip never calls the refresh; a refresh returns the exact row",
          "- an error becomes a failed row with the real reason",
          "- an unknown marker is a failed row (\"cannot tell\"), not a skip",
          "- a blank parameter is no marker; an unknown status is refused",
          "- the latest Delta version survives aged-out history (gives 12)",
          "- an unreadable Delta log gives -1, not \"no change\""]),
        ("run_log_sample.csv",
         ["- 12 cycles of log rows", "- run-07: sap.afvv failed", "- run-09: sap.crhd has no row",
          "- small inline rows"],
         ["test_nrt_cycle_health.py", "nb_check_cycle_health"],
         "One health gate turns the run red or green",
         ["- expected objects = 6 Silver views + the Gold fact = 7",
          "- run-04, skips only: green, \"all 7 objects reported\"",
          "- run-07: red; the message names sap.afvv and its reason",
          "- run-09: red; sap.crhd never reported",
          "- several failures are all named, in the expected order",
          "- a later retry that succeeded wins; other cycles' rows are ignored"]),
        ("afru.csv, operations.csv, targets.csv",
         ["- renamed like Silver with column_map.csv", "- inline rows: a same-day reversal pair,",
          "  an unknown time unit", "- an empty confirmations frame"],
         ["test_nrt_gold_workcentre.py", "nb_refresh_gold_workcentre", "(local Spark)"],
         "The Gold fact is right",
         ["- the 5 rows of the fact, every value (see 08_gold_hours)",
          "- a same-day reversal nets to zero",
          "- a later-day reversal is negative on that day: 4.0 - 2.5 = 1.5",
          "- a late posting counts on its posting date; a duplicate once: 5.5",
          "- no confirmations still gives the planned rows: 5 rows, 25.0 h",
          "- the targets unpivot drops blank weekdays: 15 rows, Fri = 6.0",
          "- an unknown time unit is not summed"]),
        ("run_log_sample.csv",
         ["- the Gold rows of 12 cycles,", "  3 of them skipped"],
         ["test_nrt_freshness.py", "nb_check_cycle_health"],
         "The freshness statistics are right",
         ["- only real refreshes count: 9 of 12",
          "- 8 windows: median 12.5, max 35.5 minutes",
          "- over 20 minutes: 06:26:30 to 06:50:30 (24.0) and 07:38:30 to 08:14:00 (35.5)",
          "- a limit of 12 minutes finds 5 windows; no refresh gives no statistics",
          "- endpoint timestamps (with T and Z) are read too"]),
        ("column_map.csv",
         ["- the 12 AFRU rows", "- inline rows out of order", "- an empty column map"],
         ["test_nrt_silver_definition.py", "nb_refresh_silver_view"],
         "Silver views only rename",
         ["- the generated view text equals sql/04_silver_mlv.sql",
          "- every source column lands, renamed: RUECK first, STZHL last",
          "- the column order follows column_order, not the input order",
          "- an empty column map is refused"]),
        ("run_log_sla.csv, cycle_run_sla.csv",
         ["- 52 Gold rows: evening, a night with", "  no postings, morning", "- run-005 takes 23 minutes",
          "- run-007: same content", "- 54 runs: run-008 failed,", "  run-009 never finished"],
         ["test_nrt_sla_measures.py", "sla/sla_measures.py", "(pure Python, no Spark)"],
         "The SLA is measured on latency only",
         ["- only the 10 cycles where the data moved have a latency",
          "- run-005 at 23.0 minutes counts as the one breach",
          "- the quiet night is no breach: data age 482 minutes, no latency",
          "- data age as the SLA would give 41 alarms; latency gives 1",
          "- cadence: the night is one window of 492.35 minutes",
          "- failed cycles come from the cycle log: run-008, run-009",
          "- the stamp moves only when the content changes; views match"]),
    ]
    y = 90
    for fake_title, fake, module, proves_title, proves in rows:
        h = (max(len(proves), len(fake), len(module) - 1) + 1) * 17.5 + 22
        list_card(s, 30, y, 330, h, fake_title, fake, kind="existing")
        card(s, 400, y, 250, h, module)
        list_card(s, 690, y, 520, h, proves_title, proves, kind="ok")
        s.arrow([(360, y + h / 2), (398, y + h / 2)])
        s.arrow([(650, y + h / 2), (688, y + h / 2)])
        y += h + 18
    card(s, 30, y + 4, 1180, 74, [
        "tests/conftest.py, with the conftest.py of the repository root",
        "loads each notebook with load_notebook (the # fabric-only cells are skipped); reads the CSV files as text,",
        "so a blank stays \"\" as in SAP, and renames them like Silver; one local SparkSession (local[1], UTC)"])
    card(s, 30, y + 96, 1180, 56, [
        "Run from the repository root (Python 3.8 venv with pyspark, pandas, openpyxl, pytest)",
        r".venv\Scripts\python -m pytest projects/near-real-time-sap-cdc/tests"], kind="plain", size=12.5)
    save_with_notes(s, "06_tests.svg", [
        "Arrows: the fake data feeds the module; the module proves the results on the right. "
        "The T-SQL and the pipeline are not run by the tests."], y + 172)


# ------------------------------------------------------------------ 07 change gate

def draw_change_gate():
    s = Svg(WIDTH, 1060, "The change gates: when a layer works, and when it only logs")
    s.container(30, 52, 1180, 950, "pl_cycle_intraday (numbers as in 02_cycle)")

    # Steps 1 and 2: the tables and their Bronze versions
    card(s, 50, 90, 400, 72, ["1. lkp_cycle_tables", "meta.v_cycle_tables: the tables of the load group;",
                              "silver_version_consumed is -1 when never read"], step=None)
    s.arrow([(250, 162), (250, 188)])
    card(s, 50, 190, 400, 110, ["2. nb_read_bronze_versions", "lists each table's _delta_log folder: the highest",
                                "commit (.json) or checkpoint version wins;",
                                "10.checkpoint, 11.json, 12.json give 12 (0 to 9 aged",
                                "out); an unreadable log gives -1"])
    card(s, 50, 330, 400, 90, ["Why -1 when the log is unreadable", "an unreadable log is not \"no change\":",
                               "-1 is never greater than the version", "consumed, and it is logged as failed"],
         kind="plain")

    # The loop per table
    panel(s, 480, 80, 715, 455, "fe_silver_views: for each table, 4 at a time (steps 3 to 3b)")
    s.decision(640, 190, 300, 120, ["3. if_bronze_changed", "bronze_version greater than",
                                    "silver_version_consumed?"])
    s.arrow([(450, 245), (465, 245), (465, 190), (488, 190)])
    card(s, 815, 154, 365, 72, ["3a. nb_refresh_silver_view", "creates the view from meta.column_map when it is",
                                "missing, then refreshes it"])
    s.arrow([(790, 190), (813, 190)], label="yes", label_at=(801, 184))
    card(s, 815, 280, 210, 90, ["3b. sp_mark_silver_refreshed", "consumed = bronze_version,",
                                "silver_refreshed_at = now;", "logs refreshed"], size=11.5)
    card(s, 1035, 280, 145, 90, ["sp_log_silver_failed", "logs failed with", "the error message"], kind="error",
         size=11.5)
    s.arrow([(920, 226), (920, 278)], label="succeeded", label_at=(928, 256), label_anchor="start")
    s.arrow([(1107, 226), (1107, 278)], label="failed", label_at=(1115, 256), label_anchor="start", color=RED)
    s.arrow([(640, 250), (640, 293)], label="no", label_at=(648, 278), label_anchor="start")
    s.decision(640, 340, 220, 90, ["bronze_version", "is -1?"])
    card(s, 500, 430, 200, 80, ["sp_log_silver_skipped", "logs failed: Bronze", "Delta log unreadable"],
         kind="error")
    card(s, 720, 430, 200, 80, ["sp_log_silver_skipped", "logs skipped:", "no Bronze change"])
    s.arrow([(585, 362), (585, 428)], label="yes", label_at=(577, 400), label_anchor="end", color=RED)
    s.arrow([(695, 362), (705, 362), (705, 400), (790, 400), (790, 428)], label="no",
            label_at=(745, 394))

    # The Gold gate
    gy = 575
    panel(s, 50, gy, 1145, 410, "Gold gate: once per run, when every table is done (steps 4 to 5b)")
    card(s, 65, gy + 40, 380, 110, ["4. lkp_gold_gate", "meta.v_gold_gate for the load group:",
                                    "source_marker = latest silver_refreshed_at",
                                    "last_marker = source_marker of the last",
                                    "Gold refresh that succeeded (run log)"])
    rows = [
        ["source_marker", "last_marker", "input_changed", "so Gold"],
        ["none: no Silver refresh", "any", "0", "is skipped"],
        ["2026-11-03 06:01:25", "none: first Gold refresh", "1", "runs"],
        ["06:49:20", "06:25:00", "1", "runs: Silver moved"],
        ["06:25:00", "06:25:00", "0", "is skipped"],
    ]
    text_line(s, 480, gy + 50, "meta.v_gold_gate: how input_changed is set (markers only grow)", 12.5, 700,
              "#37474f")
    s.table(480, gy + 60, [190, 190, 110, 200], rows, size=12, pad=6)
    s.decision(255, gy + 245, 290, 100, ["5. if_silver_changed", "input_changed = 1?"])
    s.arrow([(255, gy + 150), (255, gy + 193)])
    card(s, 90, gy + 320, 330, 60, ["sp_log_gold_skipped", "logs skipped: no Silver change"])
    s.arrow([(255, gy + 295), (255, gy + 318)], label="no", label_at=(263, gy + 312), label_anchor="start")
    card(s, 480, gy + 210, 700, 72, ["5a. nb_refresh_gold_workcentre",
                                     "refresh_with_logging asks has_input_changed again: no source marker gives failed",
                                     "(\"cannot tell\"); an error gives failed with the real reason; else rebuilds: refreshed"])
    s.arrow([(400, gy + 245), (478, gy + 245)], label="yes", label_at=(439, gy + 239))
    card(s, 480, gy + 318, 340, 72, ["5b. sp_log_gold", "writes the row the notebook returned:",
                                     "refreshed or failed, with the reason"])
    card(s, 840, gy + 318, 340, 72, ["sp_log_gold_failed", "the notebook activity itself failed:",
                                     "logs failed with the error message"], kind="error")
    s.arrow([(650, gy + 282), (650, gy + 316)], label="succeeded", label_at=(658, gy + 304), label_anchor="start")
    s.arrow([(1010, gy + 282), (1010, gy + 316)], label="failed", label_at=(1018, gy + 304), label_anchor="start",
            color=RED)
    s.arrow([(700, 535), (700, gy - 2)], label="when every table is done, failed or not",
            label_at=(710, 562), label_anchor="start")

    save_with_notes(s, "07_change_gate.svg", [
        "Numbers = the execution order, as in 02_cycle. Dashed frame = what pl_cycle_intraday runs; grey panels = "
        "the loop per table and the Gold gate.",
        "A marker is anything that only grows: a Delta version for Silver, the time Silver last changed for Gold."],
        1012)


# ------------------------------------------------------------------ 08 gold hours

def draw_gold_hours():
    s = Svg(WIDTH, 1360, "Gold: how actual, planned and target hours are computed, on the sample data")
    s.container(30, 52, 1180, 690, "build_workcentre_day in nb_refresh_gold_workcentre (step 5a of the cycle)")

    columns = [
        (45, ["lh_silver.sap.afru", "confirmations (AFRU), renamed only"], [
            (1, ["drop_duplicate_confirmations", "one row per AFRU.RUECK + AFRU.RMZHL:",
                 "a replayed package never counts twice"]),
            (2, ["to_hours", "AFRU.ISM01 in the unit AFRU.ILE01: H as is,", "MIN / 60; another unit gives NULL"]),
            (3, ["signed_actual_hours", "AFRU.STZHL set (not blank, not 00000000)",
                 "= a reversal: its hours count negative"]),
            (4, ["aggregate_actual_hours", "sum per posting day (AFRU.BUDAT) x plant", "x work centre: actual_hours"]),
        ]),
        (435, ["lh_silver.sap.operations", "operations (AFVV planning fields)"], [
            (5, ["planned_operation_hours", "AFVV.VGW03 x AFVV.MGVRG / AFVV.BMSCH",
                 "(0 or blank reads as 1), in hours by the", "unit AFVV.VGE03: H as is, MIN / 60"]),
            (6, ["aggregate_planned_hours", "sum per scheduled start day (AFVV.FSAVD)",
                 "x plant x work centre: planned_hours"]),
        ]),
        (825, ["workcentre_targets", "the raw workbook, one column per weekday"], [
            (8, ["unpivot_targets", "one row per plant, work centre and", "weekday; a blank cell is dropped"]),
        ]),
    ]
    for x, head, steps in columns:
        card(s, x, 90, 370, 56, head, kind="new")
        top = 180
        s.arrow([(x + 185, 146), (x + 185, top - 2)])
        for i, (number, lines) in enumerate(steps):
            h = 88 if len(lines) == 4 else 70
            card(s, x, top, 370, h, lines, step=number)
            top += h
            if i < len(steps) - 1:
                s.arrow([(x + 185, top), (x + 185, top + 18)])
            top += 20
    card(s, 45, 560, 760, 70, ["build_workcentre_day: the join",
                               "actual hours FULL OUTER JOIN planned hours on day x plant x work centre:",
                               "every row that has actual or planned hours"], step=7)
    s.arrow([(230, 520), (230, 558)])
    s.arrow([(620, 358), (620, 558)])
    card(s, 825, 560, 370, 70, ["add_target_hours", "joined on plant, work centre and the weekday",
                                "of the day (2026-11-02 is a Monday)"], step=9)
    s.arrow([(1010, 250), (1010, 558)])
    s.arrow([(805, 595), (823, 595)])
    card(s, 45, 650, 1150, 70, ["finish_gold_columns",
                                "missing hours = 0; rounded to 2 decimals; work_centre_key = plant|work_centre;",
                                "then refresh_gold_table writes it over lh_gold.gold.fact_workcentre_day"], step=10)
    s.arrow([(1010, 630), (1010, 648)])

    # The result on the sample data
    text_line(s, 30, 785, "The result on data/: lh_gold.gold.fact_workcentre_day (as the test expects it)", 13, 700,
              "#37474f")
    result = [
        ["production_day", "plant", "work_centre", "work_centre_key", "actual_hours", "planned_hours", "target_hours",
         "why"],
        ["2026-11-02", "PL01", "ASM01", "PL01|ASM01", "5.5", "6.0", "8.0", "see the rows below"],
        ["2026-11-02", "PL01", "PNT01", "PL01|PNT01", "3.25", "3.0", "4.0", "120 MIN + 1.25 H"],
        ["2026-11-03", "PL01", "ASM01", "PL01|ASM01", "1.5", "6.0", "8.0", "4.0 - 2.5 (late reversal)"],
        ["2026-11-03", "PL01", "PCK01", "PL01|PCK01", "0.0", "2.0", "0.0", "planned only, no target row"],
        ["2026-11-03", "PL02", "ASM01", "PL02|ASM01", "7.5", "8.0", "7.5", "base quantity 0 read as 1"],
    ]
    table_h = s.table(30, 797, [120, 70, 100, 130, 105, 110, 105, 240], result, size=12, pad=6,
                      row_kinds=["ok"] * 5)

    # The confirmations behind the first and third row
    ey = 797 + table_h + 40
    text_line(s, 30, ey, "The AFRU rows of PL01 / ASM01 in data/afru.csv (leading zeros cut)", 13, 700, "#37474f")
    rows = [
        ["RUECK / RMZHL", "posted (BUDAT)", "entered (ERSDA)", "ISM01 ILE01", "STZHL", "counts", "why"],
        ["4711 / 1", "2026-11-02", "2026-11-02", "2.5 H", "00000000", "+2.5", "a normal confirmation"],
        ["4711 / 2", "2026-11-02", "2026-11-02", "90 MIN", "00000000", "+1.5", "minutes / 60"],
        ["4711 / 3", "2026-11-02", "2026-11-02", "90 MIN", "00000002", "-1.5",
         "reverses 4711 / 2 on the same day: the pair nets to 0"],
        ["4712 / 1", "2026-11-02", "2026-11-04", "3.0 H", "00000000", "+3.0",
         "late posting: counts on BUDAT; it arrives twice, counts once"],
        ["4713 / 1", "2026-11-03", "2026-11-03", "4.0 H", "00000000", "+4.0", "a normal confirmation"],
        ["4711 / 4", "2026-11-03", "2026-11-03", "2.5 H", "00000001", "-2.5",
         "reverses 4711 / 1 on a later day: negative on 2026-11-03"],
    ]
    table_h = s.table(30, ey + 12, [110, 110, 115, 95, 90, 70, 590], rows, size=12, pad=6)
    total_y = ey + 12 + table_h + 22
    text_line(s, 30, total_y, "2026-11-02: 2.5 + 1.5 - 1.5 + 3.0 = 5.5 hours.   2026-11-03: 4.0 - 2.5 = 1.5 hours.   "
                              "AFRU.STOKZ is landed in Silver but not read: the sign comes from AFRU.STZHL alone.",
              12.5, 700, "#37474f")
    save_with_notes(s, "08_gold_hours.svg", [
        "Numbers 1 to 10 = the order inside build_workcentre_day; each box is named after its function. Dashed frame = what the notebook runs when the Gold "
        "gate opens.",
        "Planned 2026-11-02, PL01 / ASM01: 30 MIN x 10 / 1 = 5.0 h, plus 0.5 H x 4 / 2 = 1.0 h, gives 6.0 h."],
        total_y + 24)


# ------------------------------------------------------------------ 09 SLA measures

def draw_sla_measures():
    s = Svg(WIDTH, 820, "Measuring the 20-minute SLA: three measures, one verdict, failed cycles on their own")

    # What the cycle writes: two small log tables in sqldb_meta
    s.db(30, 60, 560, 110, ["meta.run_log, the Gold rows", "one row per cycle: status, logged_at (= available in Gold),",
                            "data_as_of = start of the cycle that brought the newest data,",
                            "content_value = checksum of the fact (total hours)"], kind="changed", size=12)
    s.db(650, 60, 560, 110, ["meta.cycle_run", "one row per run of pl_cycle_intraday: opened at the start,",
                             "closed at the end as succeeded or failed;",
                             "a run that stops early stays 'running'"], kind="changed", size=12)

    # The views, all T-SQL in sqldb_meta
    s.container(30, 200, 1180, 330, "T-SQL views in sqldb_meta (sql/05_sla_measures.sql): log rows only, no Spark, Gold data never read")
    cards = [
        (45, ["1. Pipeline latency = THE SLA", "data_as_of to available in Gold,", "*only cycles where the data moved",
              "(data_as_of or content_value changed)", "v_sla_pipeline_latency", "here: 10 moved cycles,",
              "9 in 11.3 to 12.0 minutes, 1 at 23.0"], "new"),
        (335, ["2. Data age", "the same subtraction on every cycle:", "how old the newest record is",
               "*grows on a quiet night by design", "v_sla_data_age", "here: up to 482 minutes overnight,",
               "nothing was posted: not a breach"], "new"),
        (625, ["3. Delivery cadence", "the window between two Gold refreshes,", "last 24 hours",
               "*a rhythm, not a latency", "v_freshness_summary (sql/03)", "here: the quiet night is one",
               "window of 492 minutes"], "new"),
        (915, ["Failed cycles", "failed at the end, or started and", "never finished (after 30 minutes)",
               "*no Gold row exists to show them", "v_sla_failed_cycles", "here: 2 cycles, both listed",
               "with their message"], "error"),
    ]
    for x, lines, kind in cards:
        card(s, x, 250, 280, 190, lines, kind=kind, size=12)
    s.arrow([(310, 170), (310, 228), (185, 228), (185, 248)])
    s.arrow([(310, 228), (475, 228), (475, 248)])
    s.arrow([(310, 228), (765, 228), (765, 248)])
    s.arrow([(930, 170), (930, 228), (1055, 228), (1055, 248)])
    note(s, 45, 470, ["Measures 1 and 2 read the stamped Gold rows (v_sla_gold_cycles: each row with its predecessor). "
                      "Measure 3 reads the Gold refreshes.",
                      "The failed cycles come from meta.cycle_run, because a cycle that stops before Gold writes no Gold row."],
         size=12)

    # The reading
    card(s, 330, 580, 580, 110, ["meta.v_sla_day_summary: one line per load group and day",
                                 "*verdict on measure 1 only: within SLA, or SLA breached",
                                 "next to it: moved cycles, min / max latency, max data age,",
                                 "failed cycles"], kind="ok", size=12.5)
    s.arrow([(185, 440), (185, 635), (328, 635)], label="the verdict", label_at=(200, 625), label_anchor="start")
    s.arrow([(475, 440), (475, 578)], dashed=True, label="shown", label_at=(483, 560), label_anchor="start")
    s.arrow([(1055, 440), (1055, 635), (912, 635)], dashed=True, label="shown", label_at=(1040, 625),
            label_anchor="end")
    note(s, 30, 730, ["Taking data age as the SLA would report 41 breaches on this fake evening, night and morning; "
                      "latency reports the 1 real one.",
                      "Cadence is still useful: it shows the cycle keeps its rhythm. "
                      "It is never quoted as the SLA."], size=12.5)
    save_with_notes(s, "09_sla_measures.svg", [
        "Solid arrows = the rows each view reads and the verdict; dashed = shown next to the verdict, never part of it. "
        "Times are UTC."], 790)


# ------------------------------------------------------------------ 10 SLA timeline

def load_sla_reading():
    """The fake log rows of the SLA tests, read through sla/sla_measures.py."""
    import csv
    import importlib.util
    sample = OUT.parent
    spec = importlib.util.spec_from_file_location("sla_measures", str(sample / "sla" / "sla_measures.py"))
    sla = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sla)
    with open(sample / "data" / "run_log_sla.csv", newline="", encoding="utf-8") as handle:
        log_rows = list(csv.DictReader(handle))
    with open(sample / "data" / "cycle_run_sla.csv", newline="", encoding="utf-8") as handle:
        cycle_runs = list(csv.DictReader(handle))
    return sla, log_rows, cycle_runs


def draw_sla_timeline():
    from datetime import datetime
    sla, log_rows, cycle_runs = load_sla_reading()
    cycles = sla.gold_cycles(log_rows)
    latencies = sla.pipeline_latency(cycles)
    failed = sla.failed_cycles(cycle_runs, datetime(2026, 11, 6, 7, 10))

    s = Svg(WIDTH, 760, "One evening, a quiet night, one morning: data age climbs all night, latency is timed only when data moves")
    t0, t1 = datetime(2026, 11, 5, 20, 0), datetime(2026, 11, 6, 7, 15)
    x0, x1 = 110, 1190

    def tx(moment):
        return x0 + (moment - t0).total_seconds() / (t1 - t0).total_seconds() * (x1 - x0)

    def axis_box(top, bottom, y_max, ticks, label):
        s.parts.append(f'<rect x="{x0}" y="{top}" width="{x1 - x0}" height="{bottom - top}" fill="#ffffff" '
                       f'stroke="#b0bec5" stroke-width="1"/>')
        for value in ticks:
            y = bottom - value / y_max * (bottom - top)
            s.parts.append(f'<line x1="{x0}" y1="{y}" x2="{x1}" y2="{y}" stroke="#eceff1" stroke-width="1"/>')
            text_line(s, x0 - 8, y + 4, str(value), 11.5, 400, "#546e7a", "end")
        text_line(s, 30, top - 10, label, 12.5, 700, "#37474f")
        return lambda value: bottom - value / y_max * (bottom - top)

    def night_band(top, bottom):
        a, b = tx(datetime(2026, 11, 5, 22, 16)), tx(datetime(2026, 11, 6, 6, 16))
        s.parts.append(f'<rect x="{a}" y="{top}" width="{b - a}" height="{bottom - top}" fill="#90a4ae" '
                       f'fill-opacity="0.13"/>')

    def limit_line(ty, text):
        y = ty(20)
        s.parts.append(f'<line x1="{x0}" y1="{y}" x2="{x1}" y2="{y}" stroke="{RED}" stroke-width="1.4" '
                       f'stroke-dasharray="6 4"/>')
        text_line(s, x1 - 6, y - 6, text, 11.5, 600, RED, "end")

    # Panel 1: data age on every cycle
    top1, bottom1 = 80, 300
    ty1 = axis_box(top1, bottom1, 500, [0, 100, 200, 300, 400, 500], "Data age, minutes: every cycle (measure 2)")
    night_band(top1, bottom1)
    points = " ".join(f"{tx(c['available_at']):.1f},{ty1(c['minutes_behind']):.1f}" for c in cycles)
    s.parts.append(f'<polyline points="{points}" fill="none" stroke="#ef6c00" stroke-width="2"/>')
    limit_line(ty1, "20 minutes")
    text_line(s, tx(datetime(2026, 11, 6, 2, 15)), top1 + 40, "no postings all night: the newest record stays at 22:03",
              12, 600, "#8a3c00", "middle")
    text_line(s, tx(datetime(2026, 11, 6, 2, 15)), top1 + 58, "data age reaches 482 minutes: correct, not a breach",
              12, 400, "#8a3c00", "middle")

    # Panel 2: latency on the moved cycles only
    top2, bottom2 = 380, 600
    ty2 = axis_box(top2, bottom2, 30, [0, 10, 20, 30], "Pipeline latency, minutes: only the cycles where the data moved (measure 1 = the SLA)")
    night_band(top2, bottom2)
    limit_line(ty2, "20-minute SLA")
    for latency in latencies:
        x, y = tx(latency["available_at"]), ty2(latency["latency_minutes"])
        color = RED if latency["over_limit"] else "#1565c0"
        s.parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{color}" stroke="#ffffff" stroke-width="1"/>')
    slow = [latency for latency in latencies if latency["over_limit"]][0]
    text_line(s, tx(slow["available_at"]) + 10, ty2(slow["latency_minutes"]) - 8,
              "%.1f minutes: the one breach" % slow["latency_minutes"], 12, 600, RED)
    text_line(s, tx(datetime(2026, 11, 6, 2, 15)), top2 + 60, "no new data, so no latency to measure", 12, 600,
              "#455a64", "middle")
    text_line(s, tx(datetime(2026, 11, 6, 6, 40)), ty2(12) + 26, "11 to 12 minutes", 12, 600, "#0d3c78", "middle")
    for run in failed:
        x = tx(run["started_at"])
        s.parts.append(f'<path d="M{x - 5:.1f},{bottom2 - 15} l10,10 m0,-10 l-10,10" stroke="{RED}" stroke-width="2"/>')
    text_line(s, tx(failed[0]["started_at"]) - 4, bottom2 - 22, "x = failed cycles, from meta.cycle_run", 11.5, 600,
              RED, "end")

    # The time axis
    for hour in range(0, 12):
        moment = datetime(2026, 11, 5, 20, 0) + __import__("datetime").timedelta(hours=hour)
        x = tx(moment)
        s.parts.append(f'<line x1="{x:.1f}" y1="{bottom2}" x2="{x:.1f}" y2="{bottom2 + 5}" stroke="#546e7a"/>')
        text_line(s, x, bottom2 + 20, moment.strftime("%H:%M"), 11.5, 400, "#546e7a", "middle")
    text_line(s, (x0 + x1) / 2, bottom2 + 40, "time the cycle landed in Gold (UTC); grey band = the night with no postings",
              12, 400, "#37474f", "middle")

    save_with_notes(s, "10_sla_timeline.svg", [
        "Drawn from data/run_log_sla.csv and data/cycle_run_sla.csv through sla/sla_measures.py, the same rows the tests use.",
        "Orange line = data age (measure 2); dots = latency of the moved cycles (measure 1); red = over the limit or failed."],
        678)


if __name__ == "__main__":
    draw_architecture()
    draw_cycle()
    draw_freshness()
    draw_at_a_glance()
    draw_data_model()
    draw_folder_map()
    draw_tests()
    draw_change_gate()
    draw_gold_hours()
    draw_sla_measures()
    draw_sla_timeline()
    print(f"written: {OUT}")
