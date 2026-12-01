"""Draw the diagrams of the near-real-time SAP CDC sample as SVG files.

    python samples/near-real-time-sap-cdc/diagrams/source/diagrams.py
    python tools/diagrams/render_png.py samples/near-real-time-sap-cdc/diagrams/*.svg

Colours, rules and the checklist: tools/diagrams/README.md.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools" / "diagrams"))

from svgkit import FONT, Svg  # noqa: E402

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
    s = Svg(WIDTH, 760, "Freshness: how often Gold really refreshed, and the windows over 20 minutes")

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


if __name__ == "__main__":
    draw_architecture()
    draw_cycle()
    draw_freshness()
    print(f"written: {OUT}")
