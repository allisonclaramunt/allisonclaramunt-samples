"""Draw the diagrams of the platform standards project as SVG files.

Run from the repository root:
    python projects/platform-standards-linter/diagrams/source/diagrams.py
    python tools/diagrams/render_png.py projects/platform-standards-linter/diagrams/*.svg

Writes, next to this folder:
    01_governance_loop.svg   written rules, linter and review, findings, shared-code fix, sharper rule
    02_linter_run.svg        the checks the linter runs over a workspace export, with one finding each
    03_review_example.svg    the column-map fix: intraday-only tables skipped before, mapped after
    04_data_model.svg        the rule catalogue, the export the linter reads, its findings, the column-map tables
    05_folder_map.svg        every folder and important file, what it is and which step of the loop it serves
    06_tests.svg             each test module, what it proves and which fake data it uses
    07_architecture.svg      where each part lives and runs: workspace, export, build pipeline, review, release
    08_rule_checks.svg       the 6 automated rules: what each check reads, catches, lets through, with examples

Colours, rules and checklist: tools/diagrams/README.md.
The example findings below hold placeholders such as <GUID>, never a real ID.
"""
import sys
from html import escape
from pathlib import Path

# The toolkit lives in <repository root>/tools/diagrams (this file: projects/<name>/diagrams/source/)
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools" / "diagrams"))

from svgkit import FONT, STYLE, Svg  # noqa: E402

OUT_DIR = Path(__file__).resolve().parents[1]
WIDTH = 1240
RED = "#c62828"
NOTES_COLOR = "#37474f"


# ---------------------------------------------------------------------------
# Small helpers on top of svgkit
# ---------------------------------------------------------------------------

def text_width(text, size, bold):
    """Rough width of a text in pixels, a little generous on purpose.

    Example: text_width("Findings", 12.5, True) -> about 60
    """
    return len(text) * size * (0.6 if bold else 0.55)


def check_fit(lines, width, height, size, name):
    """Print a warning when a text would leave its box, so the script says it before the eye does."""
    for line in lines:
        bold = line.startswith("*")
        if text_width(line.lstrip("*"), size, bold) > width - 14:
            print("WARNING %s: line too wide: %s" % (name, line))
    if len(lines) * (size + 5) > height - 8:
        print("WARNING %s: too many lines for the height %s" % (name, height))


def card(s, x, y, w, h, lines, kind="new", step=None, person=False, size=12.5):
    """A box whose first line is bold (the item's name); a line that starts with '*' is bold too.

    step   = the number of the step (execution order), drawn as a dark circle on the top-left corner.
    person = True draws a person figure on the left (for actor boxes).
    Example: card(s, 40, 80, 240, 90, ["Reviewer", "*reviews the build"], kind="actor", person=True)
    """
    s.box(x, y, w, h, [], kind=kind)
    _, stroke, color = STYLE[kind]
    left = x + (44 if person else 0)
    area = w - (44 if person else 0)
    check_fit(lines, area, h, size, lines[0])
    line_h = size + 5
    top = y + (h - len(lines) * line_h) / 2 + size - 1
    for i, line in enumerate(lines):
        bold = i == 0 or line.startswith("*")
        s.parts.append(
            f'<text x="{left + area / 2}" y="{top + i * line_h}" text-anchor="middle" font-family="{FONT}" '
            f'font-size="{size}" font-weight="{700 if bold else 400}" fill="{color}">{escape(line.lstrip("*"))}</text>')
    if person:
        draw_person(s, x + 24, y + h / 2, stroke)
    if step is not None:
        badge(s, x, y, step)
    return (x, y, w, h)


def draw_person(s, cx, cy, stroke):
    """A small person figure: a head and shoulders."""
    s.parts.append(f'<circle cx="{cx}" cy="{cy - 9}" r="7" fill="#ffffff" stroke="{stroke}" stroke-width="1.8"/>')
    s.parts.append(f'<path d="M{cx - 12},{cy + 14} Q{cx - 12},{cy} {cx},{cy} Q{cx + 12},{cy} {cx + 12},{cy + 14} Z" '
                   f'fill="#ffffff" stroke="{stroke}" stroke-width="1.8"/>')


def badge(s, x, y, number):
    """The step number in a dark circle, on the top-left corner of a box."""
    s.parts.append(f'<circle cx="{x + 3}" cy="{y + 3}" r="12" fill="#37474f" stroke="#ffffff" stroke-width="1.5"/>')
    s.parts.append(f'<text x="{x + 3}" y="{y + 7.5}" text-anchor="middle" font-family="{FONT}" font-size="12" '
                   f'font-weight="700" fill="#ffffff">{number}</text>')


def red_arrow(s, points, label=None, label_at=None, label_anchor="middle"):
    """An arrow of a failure path: red line, red head, red label."""
    if not any('id="arrow_red"' in part for part in s.parts):
        s.parts.append('<defs><marker id="arrow_red" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" '
                       'markerHeight="8" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
                       f'fill="{RED}"/></marker></defs>')
    first = len(s.parts)
    s.arrow(points, label=label, label_at=label_at, color=RED, label_anchor=label_anchor)
    s.parts[first] = s.parts[first].replace("url(#arrow)", "url(#arrow_red)")


def table_fit(col_widths, rows, size, name):
    """Print a warning when a table cell text would leave its cell."""
    for row in rows:
        for c, (cell, width) in enumerate(zip(row, col_widths)):
            for line in (cell if isinstance(cell, list) else [cell]):
                if text_width(line, size, c == 0) > width - 14:
                    print("WARNING %s: cell too wide: %s" % (name, line))


def table(s, x, y, col_widths, rows, name, size=12, row_kinds=None):
    """svgkit's table, with the fit check first. Returns the height."""
    table_fit(col_widths, rows, size, name)
    return s.table(x, y, col_widths, rows, size=size, row_kinds=row_kinds)


def heading(s, x, y, text):
    """A bold section heading, left aligned."""
    s.text(x, y, [text], size=14, anchor="start", color="#263238", bold_first=True)


def finish(s, name, notes):
    """Write the notes line(s), the colour legend and the file."""
    y = s.h + 4
    for note in notes:
        s.text(30, y, [note], size=12, anchor="start", color=NOTES_COLOR)
        y += 18
    s.h = y - 6
    s.save(str(OUT_DIR / name), auto_legend=True)
    print("wrote", OUT_DIR / name)


# ---------------------------------------------------------------------------
# 01 Governance loop
# ---------------------------------------------------------------------------

def draw_at_a_glance():
    """00_at_a_glance.svg: the idea in one line - one rule book, two ways to check it, a lesson becomes a rule."""
    s = Svg(1240, 380, "One rule book for a shared platform, checked two ways")
    card(s, 40, 120, 250, 110, ["1. One rule book", "28 rules every team follows,", "e.g. names, keys,", "data-quality checks"], kind="new")
    card(s, 370, 70, 330, 90, ["2a. Checked by a tool", "6 rules a machine can check,", "on every change"], kind="new")
    card(s, 370, 190, 330, 90, ["2b. Checked in a review", "22 rules that need judgement,", "with one checklist"], kind="actor", person=True)
    card(s, 780, 120, 240, 110, ["3. Fixed before release", "each finding is fixed", "and checked again"], kind="ok")
    s.arrow([(290, 160), (330, 160), (330, 115), (368, 115)])
    s.arrow([(290, 190), (330, 190), (330, 235), (368, 235)])
    s.arrow([(700, 115), (740, 115), (740, 160), (778, 160)])
    s.arrow([(700, 235), (740, 235), (740, 190), (778, 190)])
    card(s, 1060, 120, 150, 110, ["Release", "to test, then", "production"], kind="ok")
    s.arrow([(1020, 175), (1058, 175)])
    s.arrow([(900, 230), (900, 320), (165, 320), (165, 232)], dashed=True,
            label="a problem found in shared code becomes a new or sharper rule", label_at=(532, 312))
    finish(s, "00_at_a_glance.svg", ["Steps 1 to 3 in order. The full loop, step by step, is in section 3."])


def draw_governance_loop():
    s = Svg(WIDTH, 690, "Platform standards: written rules, two ways to check them, and a loop back")

    # Inputs and the two ways to check
    card(s, 40, 70, 280, 90, ["Workspace export", "fabric/: items in git format",
                              "config/: CSV of the control tables"], kind="existing")
    card(s, 450, 70, 320, 90, ["tools/lint_platform.py", "checks the 6 automated rules on every",
                               "change; exit code 1 on any finding"], step=2)
    card(s, 40, 240, 280, 100, ["standards/architecture_rules.md", "28 rules in 8 areas; each rule says",
                                "whether the linter or a reviewer", "checks it"], step=1)
    card(s, 450, 240, 320, 100, ["Reviewer", "*reviews the build with", "*review_checklist.md",
                                 "the 22 rules marked review, and", "writers in other workspaces"],
         kind="actor", step=3, person=True)
    s.arrow([(320, 115), (448, 115)], label="reads")
    s.arrow([(320, 265), (375, 265), (375, 140), (448, 140)], label="6 automated rules", label_at=(383, 206),
            label_anchor="start")
    s.arrow([(320, 315), (448, 315)], label="22 review rules", label_at=(384, 309))

    # Findings from both ways
    card(s, 880, 150, 320, 110, ["Findings", "linter: rule ID, file:line, message", "review: evidence, impact, fix asked",
                                 "each finding gets a decision"], kind="ok", step=4)
    s.arrow([(770, 115), (825, 115), (825, 175), (878, 175)])
    s.arrow([(770, 290), (825, 290), (825, 235), (878, 235)])

    # Decisions
    s.decision(1040, 440, 180, 100, ["Blocker?"])
    s.arrow([(1040, 260), (1040, 388)])
    s.decision(690, 440, 190, 100, ["Defect in", "shared code?"])
    s.arrow([(950, 440), (787, 440)], label="yes", label_at=(868, 434))
    card(s, 930, 560, 220, 80, ["Release", "to test, then production"], kind="ok")
    s.arrow([(1040, 490), (1040, 558)], label="no", label_at=(1048, 528), label_anchor="start")

    # Not shared code: the product build is fixed and checked again
    card(s, 300, 400, 240, 80, ["Fix in the product build", "then the linter and the", "review run again"],
         kind="error")
    s.arrow([(595, 440), (542, 440)], label="no", label_at=(568, 434))
    s.arrow([(490, 400), (490, 342)], dashed=True)

    # Shared code: an additive fix, then a sharper rule
    card(s, 560, 560, 280, 100, ["Shared-code fix, additive only", "sp_build_column_map_fixed.sql",
                                 "dry run in a transaction that", "is rolled back"], step=5)
    s.arrow([(690, 490), (690, 558)], label="yes", label_at=(698, 528), label_anchor="start")
    card(s, 40, 560, 290, 100, ["New or sharper rule", "CFG-04: read every driver table",
                                "ORC-01: one writer per table,", "in one workspace"], step=6)
    s.arrow([(560, 610), (332, 610)], label="the defect becomes a rule", label_at=(446, 604))
    s.arrow([(185, 560), (185, 342)], label="changes the rules file first", label_at=(193, 386), label_anchor="start")

    finish(s, "01_governance_loop.svg", [
        "Numbers in dark circles = the execution order of one turn of the loop. Dashed arrow = the same build "
        "goes back to the checks."])


# ---------------------------------------------------------------------------
# 02 Linter run
# ---------------------------------------------------------------------------

def draw_linter_run():
    s = Svg(WIDTH, 870, "tools/lint_platform.py: what one run does with a workspace export")

    # The two inputs of the export
    card(s, 40, 95, 220, 234, ["fabric/", "items in Fabric git format:", ".platform files, item files,",
                               "semantic model .tmdl files"], kind="existing", size=12)
    card(s, 40, 347, 220, 234, ["config/", "CSV export of the control", "tables: load_table.csv,",
                                "gold_table.csv, dq_check.csv"], kind="existing", size=12)

    s.container(315, 50, 410, 810, "lint_platform.py <workspace export>")
    s.text(790, 58, ["One example finding per check (fixtures/workspace_bad;",
                     "the DEP-01 one is planted by the tests)"], size=12, anchor="start", color="#455a64")
    checks = [
        (["check_item_names (NAM-01)", "type prefix, lowercase snake case,", "displayName = folder name"],
         ["NAM-01 fabric/pl_deliveries.DataPipeline/.platform:3", "'pl_deliveries' must be lowercase snake case",
          "shaped pl_<verb>_<thing>"]),
        (["check_hardcoded_ids (DEP-01)", "a GUID in an item file that is not", "an all-zero placeholder"],
         ["DEP-01 fabric/<item>/<file>:<line>", "hard-coded ID <GUID>: use an all-zero",
          "placeholder and a deployment parameter"]),
        (["check_calculated_columns (LAY-04)", "a TMDL line", "column <name> = <expression>"],
         ["LAY-04 .../tables/fact_sales_order.tmdl:22", "calculated column margin:",
          "build it in the Gold table instead"]),
        (["check_bronze_row_filters (LAY-01)", "a load_table.csv row with a row", "filter, active or not"],
         ["LAY-01 config/load_table.csv:2", "KNA1 (SYS_A) has a row filter:", "LAND1 = 'DE'"]),
        (["check_gold_dq_coverage (DQ-01)", "an active Gold table with no", "active check in dq_check.csv"],
         ["DQ-01 config/gold_table.csv:4", "Gold table fact_delivery has no active",
          "DQ check in dq_check.csv"]),
        (["check_source_owners (CFG-02)", "a source table with no owner", "pipeline, or with more than one"],
         ["CFG-02 config/load_table.csv:5", "VBAP (SYS_A) has 2 owner pipelines:",
          "pl_load_sales, pl_load_sales_intraday"]),
    ]
    top = 95
    for i, (step_lines, finding_lines) in enumerate(checks):
        card(s, 340, top, 360, 66, step_lines, step=i + 1, size=12)
        card(s, 780, top, 420, 66, finding_lines, kind="ok", size=12)
        s.arrow([(700, top + 33), (778, top + 33)])
        source_x = 260
        s.arrow([(source_x, top + 33), (338, top + 33)])
        if i:
            s.arrow([(520, top - 18), (520, top - 2)])
        top += 84

    card(s, 340, top, 360, 56, ["lint_workspace", "sorts all findings by file, line and rule ID"], step=7, size=12)
    s.arrow([(520, top - 18), (520, top - 2)])
    top += 74
    card(s, 340, top, 360, 66, ["main", "prints each finding as rule ID file:line", "message, then Findings: <count>"],
         step=8, size=12)
    s.arrow([(520, top - 18), (520, top - 2)])
    top += 66

    s.decision(520, top + 70, 200, 90, ["Any", "finding?"])
    s.arrow([(520, top), (520, top + 23)])
    card(s, 780, top + 37, 220, 66, ["Exit code 1", "the change fails the check"], kind="error", size=12)
    s.arrow([(620, top + 70), (778, top + 70)], label="yes", label_at=(699, top + 64))
    card(s, 40, top + 37, 220, 66, ["Exit code 0", "no finding: the change passes"], kind="ok", size=12)
    s.arrow([(420, top + 70), (262, top + 70)], label="no", label_at=(341, top + 64))

    finish(s, "02_linter_run.svg", [
        "Numbers in dark circles = the execution order (the CHECKS list of lint_workspace). Dashed frame = one run "
        "of the linter.",
        "Steps 1 to 3 read fabric/, steps 4 to 6 read config/. Every check adds its findings; none stops the run."])


# ---------------------------------------------------------------------------
# 03 Review example: the column-map fix
# ---------------------------------------------------------------------------

def draw_review_example():
    s = Svg(WIDTH, 855, "Shared-code fix: tables registered only for intraday loads got no columns")

    # The two driver tables (test data of test_std_column_map.py)
    s.text(450, 70, ["meta.load_table (batch driver)"], size=12.5, color="#263238", bold_first=True)
    s.table(300, 80, [150, 150], [["source_system", "source_table"], ["SYS_A", "AFKO"], ["SYS_A", "AFPO"],
                                  ["SYS_B", "AFKO"]], size=12)
    s.text(970, 70, ["meta.load_table_intraday (intraday driver)"], size=12.5, color="#263238", bold_first=True)
    s.table(820, 80, [150, 150], [["source_system", "source_table"], ["SYS_A", "AFRU"], ["SYS_A", "AFKO"]],
            size=12)
    s.text(970, 166 + 30, ["AFRU is registered here only"], size=12, color="#455a64")

    # Before: the batch driver only
    s.container(30, 260, 580, 330, "meta.usp_build_column_map BEFORE the fix")
    s.arrow([(450, 212), (450, 368)])
    s.text(240, 330, ["(no database guard)"], size=12, color="#78909c")
    card(s, 50, 370, 540, 56, ["registered_table", "SELECT DISTINCT ... FROM meta.load_table: the batch driver only"],
         kind="error", step=1, size=12)
    card(s, 50, 446, 540, 56, ["INSERT INTO meta.column_map",
                               "every column of meta.source_column that has no map row yet"],
         kind="existing", step=2, size=12)
    card(s, 50, 522, 540, 50, ["rows_added", "SELECT @@ROWCOUNT"], kind="existing", step=3, size=12)
    s.arrow([(320, 426), (320, 444)])
    s.arrow([(320, 502), (320, 520)])

    # After: both drivers
    s.container(630, 260, 580, 330, "meta.usp_build_column_map AFTER the fix", title_x=780)
    s.arrow([(600, 146), (700, 146), (700, 368)])
    s.arrow([(820, 130), (740, 130), (740, 368)])
    card(s, 790, 296, 400, 52, ["Database guard", "THROW 50001 unless the database is sqldb_meta"],
         step=0, size=12)
    card(s, 650, 370, 540, 56, ["registered_table", "meta.load_table UNION meta.load_table_intraday"],
         step=1, size=12)
    card(s, 650, 446, 540, 56, ["INSERT INTO meta.column_map",
                                "the same insert: only missing rows, never an update or a delete"],
         step=2, size=12)
    card(s, 650, 522, 540, 50, ["rows_added", "a second run adds 0 rows"], step=3, size=12)
    s.arrow([(990, 348), (990, 368)])
    s.arrow([(920, 426), (920, 444)])
    s.arrow([(920, 502), (920, 520)])

    # What one run leaves in the column map
    head = ["Table", "Map rows after the run", "Silver view"]
    same = [
        ["SYS_A AFKO", ["kept: order_number,", "planned_quantity"], "columns as before"],
        ["SYS_A AFPO", ["added: order_number,", "order_item"], "has columns"],
        ["SYS_B AFKO", "added: order_number", "has columns"],
    ]
    s.arrow([(320, 572), (320, 618)])
    s.table(30, 620, [120, 260, 200], [head] + same + [
        ["SYS_A AFRU", "none", ["no columns,", "and nothing fails"]]], size=12,
        row_kinds=["plain", "plain", "plain", "error"])
    s.arrow([(920, 572), (920, 618)])
    s.table(630, 620, [120, 260, 200], [head] + same + [
        ["SYS_A AFRU", ["added: confirmation_number,", "confirmation_counter, zzshift"], "has columns"]], size=12,
        row_kinds=["plain", "plain", "plain", "ok"])

    finish(s, "03_review_example.svg", [
        "Numbers in dark circles = the execution order inside the procedure. Dashed frames = one run of each version.",
        "A table in both drivers (SYS_A AFKO) is mapped once (UNION). Proof: a dry run in a rolled-back transaction, "
        "and test_std_column_map.py."])

# ---------------------------------------------------------------------------
# 04 Data model
# ---------------------------------------------------------------------------

def draw_data_model():
    s = Svg(WIDTH, 1580, "Data model: the rules, the export the linter reads, its findings, the column-map tables")

    # A. The rule catalogue
    heading(s, 30, 68, "A. The rule catalogue: standards/architecture_rules.md")
    areas = [["Area", "Prefix", "Rules", "Automated (the linter)", "Review"],
             ["Layers", "LAY", "5", "LAY-01, LAY-04", "3"],
             ["Naming", "NAM", "3", "NAM-01", "2"],
             ["Keys and members", "KEY", "3", "-", "3"],
             ["History", "HIS", "3", "-", "3"],
             ["Control tables and metadata", "CFG", "4", "CFG-02", "3"],
             ["Quality", "DQ", "3", "DQ-01", "2"],
             ["Orchestration", "ORC", "4", "-", "4"],
             ["Deployment", "DEP", "3", "DEP-01", "2"],
             ["Total", "8 areas", "28", "6 rules", "22"]]
    table(s, 30, 85, [190, 80, 60, 190, 90], areas, "areas")
    row_parts = [["Column of a rule row", "What it holds, with an example"],
                 ["ID", ["area prefix and a number, unique: LAY-01"]],
                 ["Rule", ["the rule in one sentence: Bronze lands the whole", "source table, with no row filter in the load control table"]],
                 ["Why", ["the reason: a filter chosen for one product hides", "rows from every other product"]],
                 ["Check", ["automated = the linter checks it on every change;", "review = a person checks it with the review checklist"]]]
    table(s, 700, 85, [160, 350], row_parts, "rule row")
    decisions = [["Open decision", "Status"],
                 ["Calculated tables in models (a DAX date table)", "open"],
                 ["Uniqueness check per grain (KEY-03): linter or review", "open"]]
    table(s, 700, 320, [420, 90], decisions, "open decisions")

    # B. What the linter reads and writes
    heading(s, 30, 460, "B. What the linter reads (one workspace export) and what it writes")
    s.container(30, 475, 830, 330, "Workspace export (fixtures/workspace_clean and fixtures/workspace_bad are two of them)")
    inputs = [["File of the export", "What the linter reads", "Rules"],
              ["fabric/<name>.<Type>/.platform", "folder name and type; metadata.displayName", "NAM-01"],
              ["fabric/<name>.<Type>/ every file", "every GUID, with its line", "DEP-01"],
              [["fabric/<model>.SemanticModel/", "definition/**/*.tmdl"], "lines column <name> = <expression>", "LAY-04"],
              ["config/load_table.csv", ["load_id, source_system, source_table, load_mode,", "row_filter, owner_pipeline, is_active"],
               ["LAY-01,", "CFG-02"]],
              ["config/gold_table.csv", "table_name, subject_area, is_active", "DQ-01"],
              ["config/dq_check.csv", ["check_id, target_table, check_type,", "check_rule, is_active"], "DQ-01"]]
    table(s, 45, 505, [270, 400, 115], inputs, "inputs")
    card(s, 930, 530, 280, 200, ["Finding", "one per violation:", "rule_id, file (relative path),", "line (from 1), message",
                                 "*printed as", "rule ID file:line message,", "then Findings: <count>",
                                 "exit code 1 on any finding"], kind="ok", size=12)
    s.arrow([(830, 630), (928, 630)], label="6 checks", label_at=(889, 624))

    # C. Column-map tables
    heading(s, 30, 850, "C. Column-map tables in sqldb_meta (sql/00_meta_tables.sql), used by the shared procedure")
    batch = [["meta.load_table", "batch driver"], ["load_id", "key"], ["source_system", "SYS_A, SYS_B"],
             ["source_table", "KNA1, VBAK, AFKO, ..."], ["load_mode", "FULL, DELTA"],
             ["row_filter", "must stay empty (LAY-01)"], ["owner_pipeline", "one owner (CFG-02)"], ["is_active", "1 or 0"]]
    intraday = [["meta.load_table_intraday", "intraday driver"], ["intraday_id", "key"], ["source_system", "SYS_A, SYS_B"],
                ["source_table", "AFRU, AFKO, ..."], ["interval_minutes", "change capture, minutes"],
                ["owner_pipeline", "the intraday pipeline"], ["is_active", "1 or 0"]]
    columns = [["meta.source_column", "source data dictionary"], ["source_system", "key, with the two below"],
               ["source_table", "AFKO, AFRU, ..."], ["column_name", "AUFNR, RUECK, ..."],
               ["column_text", "Order number; blank if none"], ["column_position", "order in the table"]]
    h_batch = table(s, 30, 870, [150, 220], batch, "load_table")
    h_intra = table(s, 435, 870, [180, 190], intraday, "load_table_intraday")
    h_cols = table(s, 840, 870, [150, 220], columns, "source_column")
    proc_y = 870 + h_batch + 45
    card(s, 330, proc_y, 580, 74, ["meta.usp_build_column_map (the shared procedure)",
                                   "tables: both drivers, by UNION (before the fix: the batch driver only)",
                                   "adds a map row for every source column that has none yet"], size=12)
    s.arrow([(215, 870 + h_batch), (215, proc_y + 37), (328, proc_y + 37)], label="read", label_at=(223, 870 + h_batch + 26),
            label_anchor="start")
    s.arrow([(620, 870 + h_intra), (620, proc_y - 2)], label="read since the fix", label_at=(628, 870 + h_intra + 30),
            label_anchor="start")
    s.arrow([(1025, 870 + h_cols), (1025, proc_y + 37), (912, proc_y + 37)], label="read", label_at=(1033, 870 + h_cols + 30),
            label_anchor="start")
    map_y = proc_y + 74 + 50
    column_map = [["meta.column_map", "the Silver name of every source column"], ["map_id", "identity"],
                  [["source_system,", "source_table,", "source_column"], ["unique together: one map row per", "source column"]],
                  ["destination_column", ["column_text in snake case (Order number ->", "order_number), else lower(column_name)"]],
                  ["column_position", "order in the Silver view"], ["created_at", "time of the insert (UTC)"]]
    h_map = table(s, 330, map_y, [170, 410], column_map, "column_map")
    s.arrow([(620, proc_y + 74), (620, map_y - 2)], label="insert only: never update or delete",
            label_at=(628, proc_y + 74 + 30), label_anchor="start")
    card(s, 960, map_y + 60, 250, 70, ["Silver views", "generated from meta.column_map"], kind="existing", size=12)
    s.arrow([(910, map_y + 95), (958, map_y + 95)])
    s.h = map_y + h_map + 22
    finish(s, "04_data_model.svg", [
        "A: the rules file. B: the inputs and the output of tools/lint_platform.py. C: the tables of the shared-code fix "
        "(diagram 03); their names come from sql/00_meta_tables.sql."])


# ---------------------------------------------------------------------------
# 05 Folder map
# ---------------------------------------------------------------------------

def draw_folder_map():
    s = Svg(WIDTH, 900, "Folder map: what each folder holds and which step of the loop it serves")
    steps = [(["Written rules", "28 rules, 8 areas"], "new"), (["Linter", "6 automated rules"], "new"),
             (["Review", "22 review rules"], "actor"), (["Findings", "a decision each"], "ok"),
             (["Shared-code fix", "additive only"], "new"), (["Sharper rule", "back to step 1"], "new")]
    x = 30
    for i, (lines, kind) in enumerate(steps):
        card(s, x, 62, 170, 56, lines, kind=kind, step=i + 1, size=12)
        if i:
            s.arrow([(x - 32, 90), (x - 2, 90)])
        x += 202
    rows = [["Folder or file", "What it is", "Serves step"],
            ["standards/architecture_rules.md",
             ["28 rules in 8 areas (layers, naming, keys and members, history, control tables",
              "and metadata, quality, orchestration, deployment); each rule: ID, rule, why, check"],
             ["1 the written rules", "6 a sharper rule lands here first"]],
            ["tools/lint_platform.py", ["the linter: reads a workspace export (Fabric git items plus a control-table CSV",
                                        "export); prints rule ID file:line message; exit code 1 on any finding"],
             "2 the linter"],
            ["fixtures/workspace_clean/", ["a tiny export with no findings: two notebooks, a pipeline, a semantic",
                                           "model, three control-table CSVs"], ["2 the linter (input)", "tests"]],
            ["fixtures/workspace_bad/", ["the same export with one or two planted violations of each automated",
                                         "rule; the marker @@HARDCODED_ID@@ stands where the tests plant a GUID"],
             ["2 the linter (input)", "tests"]],
            ["reviews/review_checklist.md", ["how a notebook or pipeline is reviewed: writers and schedules, concurrency,",
                                             "grain and keys, parity, failure handling, shared assets, readability"],
             "3 the review"],
            ["reviews/example_review.md", ["a fictitious review of a calendar overwritten nightly by two pipelines,",
                                           "with evidence, impact and the fix asked per finding"],
             ["3 the review", "4 the findings"]],
            ["sql/00_meta_tables.sql", ["the metadata tables of the column-mapping procedure: two driver tables,",
                                        "the source column catalogue, the column map"], "5 the shared-code fix"],
            ["sql/sp_build_column_map_before.sql", "the shared procedure before the fix: tables from the batch driver only",
             "5 the shared-code fix"],
            ["sql/sp_build_column_map_fixed.sql", ["after the fix: the union of the batch and intraday drivers; insert-only;",
                                                   "a database guard; a dry run inside a rolled-back transaction"],
             "5 the shared-code fix"],
            ["sql/column_map.py", "the procedure's logic in Python, before and after, so the tests can compare the two",
             ["5 the proof", "tests"]],
            ["tests/", "pytest, pure Python (no Spark): 5 modules (diagram 06)", "proves steps 2 and 5"],
            ["diagrams/, diagram.md", ["these pictures and source/diagrams.py (drawn with tools/diagrams/svgkit.py);",
                                       "diagram.md: the loop as a Mermaid chart"], "reading aid"]]
    h = table(s, 30, 150, [290, 620, 270], rows, "folder map")
    s.h = 150 + h + 22
    finish(s, "05_folder_map.svg", [
        "Numbers in dark circles = the steps of one turn of the governance loop (diagram 01), in execution order. "
        "The last column names the step a file serves."])


# ---------------------------------------------------------------------------
# 06 Tests
# ---------------------------------------------------------------------------

def draw_tests():
    s = Svg(WIDTH, 800, "Tests: each module, what it proves and the fake data it uses")
    s.text(195, 70, ["Fake data or fixture"], size=13, bold_first=True)
    s.text(565, 70, ["Test module (tests/)"], size=13, bold_first=True)
    s.text(985, 70, ["What it proves"], size=13, bold_first=True)
    rows = [
        (["fixtures/ (conftest.py)", "workspace_clean, read in place;", "workspace_bad, copied per test with a",
          "made-up GUID planted for the marker"],
         ["test_std_linter_fixtures.py", "the two stored exports"],
         ["Every planted violation, nothing else", "exact rule ID, file and line; every automated rule is",
          "planted; the clean export gives none; the stored copy", "holds no real GUID; printed lines and exit codes"]),
        (["make_workspace (conftest.py)", "a small export written per test into a", "temporary folder; empty control-table CSVs",
          "fill the gaps"],
         ["test_std_linter_rules.py", "each check alone"],
         ["Each check flags and lets through the right lines", "names and display names; calculated columns versus",
          "measures and quoted names; spaces-only filters; inactive", "rows; multi-line CSV fields; DQ match without case;",
          "one owner per system and table"]),
        (["made-up GUIDs", "built at test time (uuid5), plus", "all-zero placeholders and logicalIds"],
         ["test_std_guid_rule.py", "DEP-01"],
         ["Only all-zero placeholders pass", "fully zero, logicalIds, upper case pass; real-looking",
          "GUIDs and one non-zero early block fail; GUIDs found", "with their line in any item file; control-table IDs are not",
          "item IDs"]),
        (["driver rows in the test", "batch: SYS_A AFKO, AFPO; SYS_B AFKO;", "intraday: SYS_A AFRU, AFKO;",
          "an existing map for SYS_A AFKO"],
         ["test_std_column_map.py", "sql/column_map.py and the T-SQL"],
         ["The fix maps intraday-only tables and only adds", "before the fix the intraday-only table gets no columns,",
          "after it, it does; existing names are kept; a table in", "both drivers is mapped once; a second run adds nothing;",
          "the T-SQL reads both drivers, never updates or deletes"]),
        (["standards/architecture_rules.md", "and the linter's AUTOMATED_RULES", "and CHECKS lists"],
         ["test_std_rules_catalogue.py", "the rules file and the linter agree"],
         ["The rules file and the linter agree", "unique rule IDs; 8 areas; the areas table matches the",
          "rules; every rule has a reason and a check; the", "automated rules are exactly the linter's checks"]),
    ]
    y = 90
    for fixture, module, proves in rows:
        card(s, 30, y, 330, 104, fixture, kind="existing", size=12)
        card(s, 420, y, 290, 104, module, size=12)
        card(s, 770, y, 440, 104, proves, kind="ok", size=12)
        s.arrow([(360, y + 52), (418, y + 52)])
        s.arrow([(710, y + 52), (768, y + 52)])
        y += 122
    s.text(30, y + 14, ["Run from the repository root (Python 3.8 venv with pytest; pure Python, no Spark):"], size=12.5,
           anchor="start", color=NOTES_COLOR, bold_first=True)
    s.text(30, y + 36, [".venv\\Scripts\\python -m pytest projects/platform-standards-linter/tests"], size=12.5,
           anchor="start", color=NOTES_COLOR)
    s.h = y + 62
    finish(s, "06_tests.svg", ["Each row: the fake data on the left is what the test module in the middle reads; "
                               "the right box is what the module proves."])


# ---------------------------------------------------------------------------
# 07 Architecture
# ---------------------------------------------------------------------------

def draw_architecture():
    s = Svg(WIDTH, 600, "Architecture: where each part lives and runs")

    # The rules feed both ways of checking
    card(s, 370, 60, 840, 56, ["standards/architecture_rules.md",
                               "28 rules in 8 areas: 6 checked by the linter (automated), 22 by a reviewer (review)"])

    # Where the change starts
    card(s, 40, 150, 240, 70, ["Engineer", "changes a notebook,", "pipeline or model"], kind="actor", step=1, person=True,
         size=12)
    card(s, 40, 270, 240, 70, ["Fabric workspace", "development; items", "synced to git"], kind="existing", size=12)
    s.db(40, 395, 240, 100, ["sqldb_meta", "metadata database: load,", "Gold and DQ control tables;", "the shared procedures"],
         kind="existing", size=12)
    s.arrow([(160, 220), (160, 268)])

    # The export
    s.container(350, 240, 260, 280, "Workspace export")
    badge(s, 350, 240, 2)
    card(s, 370, 270, 220, 70, ["fabric/", "items in Fabric git format:", ".platform, item files, .tmdl"], kind="existing",
         size=12)
    card(s, 370, 410, 220, 80, ["config/", "CSV export of sqldb_meta:", "load_table, gold_table,", "dq_check"],
         kind="existing", size=12)
    s.arrow([(280, 305), (368, 305)], label="git sync", label_at=(318, 299))
    s.arrow([(280, 450), (368, 450)], label="CSV export", label_at=(318, 444))

    # The build pipeline runs the linter
    s.container(650, 160, 270, 360, "Build pipeline")
    card(s, 670, 195, 230, 80, ["tools/lint_platform.py", "the 6 automated rules on", "the whole export"], step=3, size=12)
    s.arrow([(785, 116), (785, 193)], label="6 automated rules", label_at=(793, 140), label_anchor="start")
    s.arrow([(590, 305), (624, 305), (624, 225), (668, 225)])
    s.arrow([(590, 450), (638, 450), (638, 255), (668, 255)])
    s.decision(785, 400, 190, 90, ["Any", "finding?"])
    s.arrow([(785, 275), (785, 353)])
    card(s, 670, 545, 230, 44, ["Exit code 1", "the change is blocked"], kind="error", size=12)
    red_arrow(s, [(785, 445), (785, 543)], label="yes", label_at=(793, 500), label_anchor="start")

    # Review, then release
    card(s, 970, 360, 240, 80, ["Reviewer", "review_checklist.md;", "writers in other workspaces"], kind="actor", step=4,
         person=True, size=12)
    s.arrow([(1090, 116), (1090, 358)], label="22 review rules", label_at=(1098, 240), label_anchor="start")
    s.arrow([(880, 400), (968, 400)], label="no", label_at=(924, 394))
    card(s, 970, 500, 240, 70, ["Release pipeline", "to test, then production"], kind="existing", step=5, size=12)
    s.arrow([(1090, 440), (1090, 498)], label="approved", label_at=(1098, 474), label_anchor="start")
    s.h = 610
    finish(s, "07_architecture.svg", [
        "Numbers in dark circles = the execution order for one change. Dashed frames = what the export holds and what "
        "the build pipeline runs.",
        "The build and release pipeline files are not part of this project: the linter is a plain script with an exit code."])


# ---------------------------------------------------------------------------
# 08 Rule checks
# ---------------------------------------------------------------------------

def draw_rule_checks():
    s = Svg(WIDTH, 900, "The 6 automated rules: what each check reads, catches and lets through")
    rows = [["Rule", "Check (function)", "Reads", "Catches", "Lets through", "Example in fixtures/workspace_bad"],
            ["NAM-01", "check_item_names", [".platform of every", "item folder"],
             ["no type prefix (nb_, pl_, sm_, lh_);", "not lowercase snake case;", "nb_ or pl_ without a verb and a",
              "thing; displayName not the folder"],
             ["nb_load_sales,", "pl_load_sales_intraday;", "sm_sales, lh_gold: one word", "is enough there"],
             ["nb_BuildCustomer: not lowercase", "snake case; pl_deliveries: needs", "pl_<verb>_<thing>"]],
            ["DEP-01", "check_hardcoded_ids", ["every file of every", "item"],
             ["a GUID that is not an all-zero", "placeholder"],
             ["logicalIds: zeros plus a", "counter, upper case too;", "IDs in config/ (they", "belong there)"],
             ["pipeline-content.json:53 of", "pl_load_sales: the ID the tests", "plant for @@HARDCODED_ID@@"]],
            ["LAY-04", "check_calculated_columns", [".tmdl files of", "semantic models"],
             ["a line column <name> = <expr>,", "with a quoted or a bare name"],
             ["measures; source columns", "(no = sign); .tmdl files", "outside a semantic model"],
             ["fact_sales_order.tmdl:22 margin;", "dim_customer.tmdl:16", "'Customer Label'"]],
            ["LAY-01", "check_bronze_row_filters", ["config/", "load_table.csv"],
             ["a row_filter on any row, active", "or not: an inactive row can be", "switched on"],
             ["blank or spaces-only", "filters"],
             ["load_table.csv:2 KNA1 (SYS_A):", "LAND1 = 'DE'; line 4 VBAK:", "ERDAT >= '20240101'"]],
            ["DQ-01", "check_gold_dq_coverage", ["config/gold_table.csv,", "config/dq_check.csv"],
             ["an active Gold table with no", "active check (names matched", "without case)"],
             ["inactive Gold tables", "(dim_sales_channel_old)"],
             ["gold_table.csv:4 fact_delivery:", "no check; line 5 dim_material:", "only an inactive check"]],
            ["CFG-02", "check_source_owners", ["config/", "load_table.csv"],
             ["an active source table (per", "source system) with no owner", "pipeline, or with more than one"],
             ["the same owner on", "several rows; inactive", "rows"],
             ["load_table.csv:5 VBAP (SYS_A):", "pl_load_sales and", "pl_load_sales_intraday;", "line 8 LIKP: no owner"]]]
    h = table(s, 30, 60, [80, 190, 160, 270, 210, 270], rows, "rule checks")
    s.h = 60 + h + 22
    finish(s, "08_rule_checks.svg", [
        "Rows in the order lint_workspace runs the checks (its CHECKS list). Every check adds its findings; none stops "
        "the run.",
        "Run on the stored bad export, the linter gives 10 findings: every planted one except DEP-01, which only the "
        "tests plant."])


if __name__ == "__main__":
    draw_at_a_glance()
    draw_governance_loop()
    draw_linter_run()
    draw_review_example()
    draw_data_model()
    draw_folder_map()
    draw_tests()
    draw_architecture()
    draw_rule_checks()
