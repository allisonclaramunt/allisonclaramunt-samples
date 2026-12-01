"""Draw the diagrams of the platform standards sample as SVG files.

Run from the repository root:
    python samples/platform-standards-linter/diagrams/source/diagrams.py
    python tools/diagrams/render_png.py samples/platform-standards-linter/diagrams/*.svg

Writes, next to this folder:
    01_governance_loop.svg   written rules, linter and review, findings, shared-code fix, sharper rule
    02_linter_run.svg        the checks the linter runs over a workspace export, with one finding each
    03_review_example.svg    the column-map fix: intraday-only tables skipped before, mapped after

Colours, rules and checklist: tools/diagrams/README.md.
The example findings below hold placeholders such as <GUID>, never a real ID.
"""
import sys
from html import escape
from pathlib import Path

# The toolkit lives in <repository root>/tools/diagrams (this file: samples/<name>/diagrams/source/)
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

def draw_governance_loop():
    s = Svg(WIDTH, 690, "Platform standards: written rules, two ways to check them, and a loop back")

    # Inputs and the two ways to check
    card(s, 40, 70, 280, 90, ["Workspace export", "fabric/: items in git format",
                              "config/: CSV of the metadata database"], kind="existing")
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
    card(s, 40, 347, 220, 234, ["config/", "CSV export of the metadata", "database: load_table.csv,",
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


if __name__ == "__main__":
    draw_governance_loop()
    draw_linter_run()
    draw_review_example()
