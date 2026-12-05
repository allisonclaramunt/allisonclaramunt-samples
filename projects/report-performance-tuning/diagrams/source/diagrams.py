"""Draw the diagrams of the report performance project as SVG files.

    python projects/report-performance-tuning/diagrams/source/diagrams.py
    python tools/diagrams/render_png.py projects/report-performance-tuning/diagrams/*.svg

Writes, next to this folder:
    00_at_a_glance.svg      the whole method in one picture
    01_architecture.svg     Gold, the band notebook, the model, the report page and the measuring tool
    02_method.svg           one tuning round, step by step, with the figure guard
    03_data_model.svg       every table of sm_inventory and how it relates; the band tables stand alone
    04_band_table.svg       the bands of both groups on a number line: limits, zero and blank
    05_measure_patterns.svg the three slow patterns and their fast rewrite
    06_folder_map.svg       every folder and file, and when it is used
    07_tests.svg            each test module, what it proves and the fake data it uses
    08_real_query.svg       why a hand-written query hid the slow part, and what the real query does

Colours, rules and the checklist: tools/diagrams/README.md.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools" / "diagrams"))

from svgkit import DECISION, STYLE, Svg  # noqa: E402

OUT = Path(__file__).resolve().parents[1]
WIDTH = 1240
RED = "#c62828"

# The legend words of this project (the same colours as every other diagram)
LEGEND = {"new": "Built in this project", "changed": "Changes on every run", "existing": "Source or platform item",
          "error": "Failure path", "ok": "Result / output", "actor": "Person", "decision": "Decision (yes / no)"}


# ------------------------------------------------------------------ small helpers

def legend(s, kinds):
    """A legend strip at the bottom with only the kinds used, in the usual order."""
    if not kinds:
        return
    y = s.h + 7
    s.text(30, y + 13, ["Colours:"], size=12, anchor="start", color="#37474f", bold_first=True)
    x = 95
    for kind in [k for k in LEGEND if k in kinds]:
        if kind == "decision":
            fill, stroke, _ = DECISION
            s.parts.append(f'<polygon points="{x+8},{y-1} {x+17},{y+8} {x+8},{y+17} {x-1},{y+8}" '
                           f'fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
        else:
            fill, stroke, _ = STYLE[kind]
            s.parts.append(f'<rect x="{x}" y="{y}" width="16" height="16" rx="3" fill="{fill}" '
                           f'stroke="{stroke}" stroke-width="1.6"/>')
        s.text(x + 22, y + 13, [LEGEND[kind]], size=12, anchor="start", color="#37474f")
        x += 34 + len(LEGEND[kind]) * 6.3
    s.h += 40


def save(s, name):
    legend(s, s.used)
    s.save(str(OUT / name))


def note(s, x, y, lines, size=12.5):
    """Plain explanation lines, left aligned."""
    s.text(x, y, lines, size=size, color="#37474f", anchor="start")


def caption(s, x, y, text):
    s.text(x, y, [text], size=13, color="#37474f", anchor="start", bold_first=True)


def panel(s, x, y, w, h, title):
    """A solid light panel with its title top left."""
    s.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="#f1f4f6" '
                   f'stroke="#b0bec5" stroke-width="1.2"/>')
    s.text(x + 14, y + 20, [title], size=12.5, color="#455a64", anchor="start", bold_first=True)


# ------------------------------------------------------------------ 00 at a glance

def draw_at_a_glance():
    s = Svg(WIDTH, 560, "Faster report pages, same figures: measure the real query, rewrite, prove, then claim")
    y, h, w, gap = 90, 120, 210, 34
    xs = [30 + i * (w + gap) for i in range(5)]
    boxes = [
        (["1. A slow visual", "a matrix or an", "\"Expand all\" that users", "wait for"], "existing"),
        (["2. The real query", "Performance Analyzer", "export: the DAX that", "Power BI really sent"], "new"),
        (["3. The slow measure", "time one column at a", "time at the lowest", "level of the visual"], "new"),
        (["4. The rewrite", "fast twin beside the", "slow measure, same", "name without (before)"], "new"),
        (["5. Prove, then claim", "same rows and figures", "first; timings of the", "same moment second"], "new"),
    ]
    for x, (lines, kind) in zip(xs, boxes):
        s.box(x, y, w, h, lines, kind=kind, size=12.5)
    for a, b in zip(xs, xs[1:]):
        s.arrow([(a + w, y + h / 2), (b - 2, y + h / 2)])

    caption(s, 30, 270, "Three slow patterns this project fixes (details in 05_measure_patterns)")
    patterns = [
        (["Filter by the whole fact", "a unit list filtered by the fact", "table in every cell", "-> group the cell's fact rows"]),
        (["1 on empty combinations", "a filter measure that answers 1", "where no data exists", "-> only where fact rows exist"]),
        (["Expensive check first", "a per-row check before a", "cheap test, a day searched per row", "-> cheap test first, day once"]),
    ]
    for i, lines in enumerate(patterns):
        s.box(30 + i * 400, 290, 380, 100, lines, kind="new", size=12.5)

    s.box(30, 420, 580, 70, ["Band table in Gold", "value bands as rows (no gap, no overlap), read by a slicer and one measure"],
          kind="new", size=12.5)
    s.box(630, 420, 580, 70, ["Figure guard", "no speed-up is reported unless the rows before and after are equal"],
          kind="ok", size=12.5)
    note(s, 30, 525, ["All timings, rows and amounts in this project are fictitious."])
    save(s, "00_at_a_glance.svg")


# ------------------------------------------------------------------ 01 architecture

def draw_architecture():
    s = Svg(WIDTH, 760, "Where each part sits: Gold, the band notebook, the model, the page and the measuring tool")
    # Gold column
    s.db(40, 80, 330, 110, ["lh_gold (Gold)", "fact_inventory_position (daily snapshot)", "fact_sales_order_line",
                            "dim_date, dim_material, dim_plant, dim_unit"], kind="existing", size=12)
    s.box(40, 240, 330, 90, ["nb_build_change_bands", "checks the band definitions (no gap,", "no overlap) and writes them"],
          kind="new", size=12.5)
    s.db(40, 380, 330, 90, ["gold.dim_change_band", "13 bands in two groups:", "value change and price change"],
         kind="new", size=12)
    s.arrow([(205, 330), (205, 378)], label="writes", label_at=(215, 357), label_anchor="start")

    # Model
    s.box(460, 120, 330, 300, ["sm_inventory (import mode)", "facts and dimensions from Gold",
                               "two band tables, no relationship", "",
                               "each slow measure with its fast twin:", "'Order Unit (before)' and 'Order Unit'",
                               "'Moving Price Local (before)' and ...", "", "the report uses the fast ones;",
                               "both stay to be timed and compared"], kind="new", size=12.5)
    s.arrow([(370, 135), (458, 175)], label="import refresh", label_at=(405, 132))
    s.arrow([(370, 425), (458, 370)], label="import refresh", label_at=(405, 425))

    # Report page
    s.box(880, 120, 320, 150, ["Inventory page (report)", "matrix: material group > material", "> plant; two band slicers;",
                               "visual filters \"is 1\" on the", "two band measures"], kind="ok", size=12.5)
    s.arrow([(790, 195), (878, 195)], label="queries", label_at=(834, 188))

    s.box(880, 320, 320, 100, ["Analyst in Power BI Desktop", "Performance Analyzer: start", "recording, refresh, export"],
          kind="actor", size=12.5)
    s.arrow([(1040, 320), (1040, 272)], label="times", label_at=(1050, 300), label_anchor="start")

    # Tool
    s.box(460, 520, 330, 140, ["perf_check (Python, local)", "reads the JSON exports: time per", "visual, the real DAX query;",
                               "runs the figure guard; reports a", "speed-up only when figures match"], kind="new", size=12.5)
    s.box(880, 520, 320, 70, ["Exports, before and after", "JSON + result rows as CSV"], kind="changed", size=12.5)
    s.arrow([(1040, 420), (1040, 518)], label="export", label_at=(1050, 470), label_anchor="start")
    s.arrow([(878, 555), (792, 555)], label="reads", label_at=(835, 548))
    s.box(880, 620, 320, 56, ["Timing report", "or \"no speed-up reported\""], kind="ok", size=12.5)
    s.arrow([(790, 640), (878, 640)])
    note(s, 40, 720, ["Solid arrows: data or requests.  The model is import mode over the lakehouse SQL endpoint; "
                      "the same measure patterns apply to Direct Lake."])
    save(s, "01_architecture.svg")


# ------------------------------------------------------------------ 02 method

def draw_method():
    s = Svg(WIDTH, 980, "One tuning round, step by step: no speed-up claim before the figures are proven equal")
    cx, w = 420, 440
    x = cx - w / 2
    steps = [
        (["1. Record the slow visual", "Performance Analyzer in Desktop: start recording,", "refresh visuals, export the JSON"], "actor"),
        (["2. Take the real query", "QueryText of the visual (perf_check saves it as", ".dax); never a query written by hand"], "new"),
        (["3. Find the slow measure", "run the real query one column at a time at the", "lowest level of the visual"], "new"),
        (["4. Write the fast twin", "a new measure beside '<name> (before)';", "same meaning, cheaper order of work"], "new"),
        (["5. Run the real query on both", "old and new measures, same model, same", "moment; save the rows as CSV"], "new"),
    ]
    top, h, gap = 70, 76, 30
    for i, (lines, kind) in enumerate(steps):
        y = top + i * (h + gap)
        s.box(x, y, w, h, lines, kind=kind, size=12.5)
        if i:
            s.arrow([(cx, y - gap), (cx, y - 2)])
    y_last = top + 4 * (h + gap) + h
    s.decision(cx, y_last + 90, 300, 120, ["6. Same rows,", "same figures?"])
    s.arrow([(cx, y_last), (cx, y_last + 28)])
    # no: back to the rewrite
    s.box(860, y_last + 52, 340, 76, ["No speed-up reported", "perf_check lists every difference;", "fix the rewrite (step 4)"],
          kind="error", size=12.5)
    s.arrow([(cx + 150, y_last + 90), (858, y_last + 90)], label="no", label_at=(700, y_last + 90), color=RED)
    s.arrow([(1030, y_last + 52), (1030, 70 + 3 * (h + gap) + h / 2), (642, 70 + 3 * (h + gap) + h / 2)],
            dashed=True, color=RED, label="back to step 4", label_at=(1040, 540), label_anchor="start")
    # yes: time it
    y7 = y_last + 190
    s.box(x, y7, w, 76, ["7. Time it", "several runs each, without cache, before and", "after in the same session; ranges, not best run"],
          kind="new", size=12.5)
    s.arrow([(cx, y_last + 150), (cx, y7 - 2)], label="yes", label_at=(cx + 10, y_last + 172), label_anchor="start")
    s.box(x, y7 + 106, w, 76, ["8. Release and re-measure", "merge, refresh, then measure the live page again;", "report \"at least N x faster\""],
          kind="ok", size=12.5)
    s.arrow([(cx, y7 + 76), (cx, y7 + 104)])
    s.box(860, y7, 340, 76, ["Warning in the report", "before and after more than 60 min", "apart: capacity load can explain it"],
          kind="changed", size=12.5)
    s.arrow([(cx + w / 2, y7 + 38), (858, y7 + 38)], dashed=True, label="runs far apart", label_at=(750, y7 + 38))
    save(s, "02_method.svg")


# ------------------------------------------------------------------ 03 data model

def table_box(s, x, y, w, title, columns, kind="existing"):
    lines = [title] + columns
    h = len(lines) * 18 + 22
    s.box(x, y, w, h, lines, kind=kind, size=12)
    return (x, y, w, h)


def draw_data_model():
    s = Svg(WIDTH, 820, "sm_inventory: two facts, four dimensions, and two band tables with no relationship")
    inv = table_box(s, 450, 80, 340, "fact_inventory_position", [
        "snapshot_date_key, material_key, plant_key", "stock_qty, stock_value_eur", "moving_price_local, has_stock",
        "measures: stock value, moving price,", "band filters (each with its (before) twin)"], kind="new")
    orders = table_box(s, 450, 440, 340, "fact_sales_order_line", [
        "sales_order, sales_order_item", "order_date_key, material_key, plant_key", "unit_key, order_qty, order_value_eur",
        "measures: Order Unit, Order Value per Unit", "(each with its (before) twin)"], kind="new")
    date = table_box(s, 40, 250, 280, "dim_date", ["date_key (yyyymmdd), date", "year, month_name"])
    material = table_box(s, 920, 160, 280, "dim_material", ["material_key, material (MATNR)", "material_name, material_group"])
    plant = table_box(s, 920, 330, 280, "dim_plant", ["plant_key, plant (WERKS)", "plant_name, currency"])
    unit = table_box(s, 920, 560, 280, "dim_unit_of_measure", ["unit_key, unit_code (MEINS)", "unit_name"])

    def link(points, label):
        s.arrow(points, label=label, label_at=None)

    s.arrow([(450, 150), (380, 150), (380, 300), (322, 300)])
    s.arrow([(450, 510), (380, 510), (380, 320), (322, 320)])
    s.text(330, 290, ["date_key"], size=11.5, color="#455a64", anchor="start")
    s.arrow([(790, 140), (860, 140), (860, 200), (918, 200)])
    s.arrow([(790, 170), (850, 170), (850, 370), (918, 370)])
    s.arrow([(790, 480), (880, 480), (880, 390), (918, 390)])
    s.arrow([(790, 500), (900, 500), (900, 220), (918, 220)])
    s.arrow([(790, 550), (840, 550), (840, 600), (918, 600)], label="unit_key", label_at=(880, 600))

    # band tables alone
    panel(s, 40, 600, 400, 170, "Disconnected: read by one measure each")
    s.box(60, 635, 170, 120, ["value_change_band", "band_name (slicer)", "band_sort, lower,", "upper, band_kind"],
          kind="new", size=12)
    s.box(250, 635, 170, 120, ["price_change_band", "band_name (slicer)", "band_sort, lower,", "upper, band_kind"],
          kind="new", size=12)
    note(s, 470, 700, ["Arrows: many-to-one relationships, fact to dimension (single direction).",
                       "The band tables have no relationship: Power BI cannot join a measure",
                       "to a range, so [Value Change In Selected Bands] tests the picked bands."])
    save(s, "03_data_model.svg")


# ------------------------------------------------------------------ 04 band table

def number_line(s, y, title, bands, ticks, extra):
    """Draw one band group as coloured segments on a line; bands = list of (start_px, end_px, label)."""
    caption(s, 40, y - 40, title)
    for x1, x2, label in bands:
        s.parts.append(f'<rect x="{x1}" y="{y}" width="{x2 - x1}" height="44" fill="{STYLE["new"][0]}" '
                       f'stroke="{STYLE["new"][1]}" stroke-width="1.4"/>')
        s.text((x1 + x2) / 2, y + 27, [label], size=11.5, color=STYLE["new"][2])
    s._use("new")
    for x, label, included_right in ticks:
        s.parts.append(f'<line x1="{x}" y1="{y - 6}" x2="{x}" y2="{y + 50}" stroke="#263238" stroke-width="1.6"/>')
        s.text(x, y + 68, [label], size=11.5, color="#263238")
        # filled dot on the side that includes the limit
        cx = x + 6 if included_right else x - 6
        s.parts.append(f'<circle cx="{cx}" cy="{y - 10}" r="4" fill="#263238"/>')
    for x, w, lines, kind in extra:
        s.box(x, y - 4, w, 52, lines, kind=kind, size=11.5)


def draw_band_table():
    s = Svg(WIDTH, 560, "The band table: every value in exactly one band, 0 and blank in bands of their own")
    left, right = 40, 900
    cuts = [left, 230, 400, 560, 730, right]
    number_line(s, 110, "Stock value change (EUR), last day minus first day of the picked dates", [
        (cuts[0], cuts[1], "Decrease 2,500 or more"), (cuts[1], cuts[2], "Decrease 250 to 2,500"),
        (cuts[2], cuts[3], "Small change"), (cuts[3], cuts[4], "Increase 250 to 2,500"),
        (cuts[4], cuts[5], "Increase 2,500 or more")],
        [(230, "-2,500", True), (400, "-250", True), (560, "250", True), (730, "2,500", True)],
        [(930, 130, ["No change", "exactly 0"], "new")])
    number_line(s, 270, "Moving price change, % of the first day's price (plants have their own currency)", [
        (cuts[0], cuts[1], "Down 20 % or more"), (cuts[1], cuts[2], "Down 5 to 20 %"),
        (cuts[2], cuts[3], "Within 5 %"), (cuts[3], cuts[4], "Up 5 to 20 %"), (cuts[4], cuts[5], "Up 20 % or more")],
        [(230, "-20 %", True), (400, "-5 %", True), (560, "5 %", True), (730, "20 %", True)],
        [(930, 130, ["No change", "exactly 0"], "new"), (1075, 135, ["No price on", "one of the days"], "new")])
    note(s, 40, 390, [
        "Rules: the lower limit is included (filled dot on its right), the upper limit excluded; the outer bands are open.",
        "A change of exactly 0 is never in \"Small change\" or \"Within 5 %\": in DAX a blank equals 0, so 0 and blank get",
        "their own bands (band_kind zero / blank) and the measures test blank first, then 0, then the ranges.",
        "A price of 0 is no price (positions without stock carry 0), so a change from or to 0 lands in \"No price on one of the days\".",
        "",
        "nb_build_change_bands refuses to write a gap, an overlap, a closed outer end, a missing zero band or limits on zero / blank;",
        "sql/01_gold_change_band_checks.sql proves the written table the same way. A new limit = a changed row, then a model refresh.",
    ])
    save(s, "04_band_table.svg")


# ------------------------------------------------------------------ 05 measure patterns

def draw_measure_patterns():
    s = Svg(WIDTH, 520, "Three slow patterns and their fast rewrite (both versions live side by side in sm_inventory)")
    rows = [
        ["Pattern", "Before (slow)", "After (fast)", "Why it is faster"],
        [["1. Unit of a cell", "Order Unit,", "Order Value per Unit"],
         ["CALCULATETABLE ( VALUES ( unit_code ),", "    fact_sales_order_line )", "plus a second fact filter for", "the unknown member"],
         ["SUMMARIZE ( fact_sales_order_line,", "    dim_unit_of_measure[unit_code] )", "unknown-member test dropped", "(it found no row)"],
         ["The old one filters the unit list by the", "whole fact table in every cell; the new", "one groups only the cell's fact rows.",
          "\"Expand all\" at line level stops crawling."]],
        [["2. Band filter", "Value / Price Change", "In Selected Bands"],
         ["returns 1 on every combination of", "material group x material x plant,", "also with no inventory row;",
          "works out the change on every row"],
         ["nothing where no inventory row exists;", "1 at once when no band is picked;", "change only when a band is picked;",
          "no stock on any day = change 0"],
         ["The visual evaluated the full cross-join", "of three dimensions; now only the", "combinations that exist, and the",
          "change only where it can matter."]],
        [["3. Moving price", "Local, Local Start,", "Change %"],
         ["\"one material in one plant\" first,", "on every row; last day searched", "per row (LASTNONBLANK); Change %",
          "runs the check twice"],
         ["last / first snapshot day without", "material and plant filters (the", "same answer for every row); price > 0",
          "first, then the check, once"],
         ["The expensive DISTINCTCOUNT runs only", "where a price exists; the day lookup is", "the same small query for every row,",
          "answered from the engine's cache."]],
    ]
    s.table(40, 70, [190, 330, 330, 310], rows, size=12, row_kinds=["plain", "plain", "plain"])
    note(s, 40, 400, [
        "Same meaning, with one edge case: a material missing on the last snapshot day now shows no price, where the old measure",
        "showed its last earlier price. The figure guard runs on real rows to prove whether that case exists before any claim.",
        "Measure names and meanings are kept: only the inside of a measure changes, so every report on the model stays valid.",
    ])
    s.box(40, 466, 1160, 30, ["Rule: every row the business asked for stays; the speed comes from cheaper measures, never from hiding rows."],
          kind="ok", size=12.5)
    save(s, "05_measure_patterns.svg")


# ------------------------------------------------------------------ 06 folder map

def draw_folder_map():
    s = Svg(WIDTH, 640, "Folder map: every folder and file, and when it is used")
    rows = [
        ["Folder / file", "What it holds", "Used when"],
        ["fabric/nb_build_change_bands.Notebook", ["band definitions as rows; checks (no gap, no overlap,", "one zero band); writes gold.dim_change_band"],
         "after a band limit changes, then a model refresh"],
        ["fabric/sm_inventory.SemanticModel", ["TMDL: 2 facts, 4 dimensions, 2 band tables;", "7 slow measures beside their fast twins"],
         "in Power BI: timing and comparing both versions"],
        ["sql/01_gold_change_band_checks.sql", ["read-only checks of the written band table", "on the lakehouse SQL endpoint"],
         "after each run of the notebook"],
        ["perf_check/performance_export.py", ["reads a Performance Analyzer export: time per", "visual, DAX time, the real query"],
         "every tuning round"],
        ["perf_check/figure_guard.py", ["compares result rows before and after:", "keys, figures, blank vs 0"], "before any speed claim"],
        ["perf_check/compare_runs.py", ["command line: ranges per visual, same-moment", "warning, speed-up only after the guard"],
         "to write the timing report"],
        ["data/performance_analyzer/", ["fake exports (real structure) before and after,", "and the script that writes them"], "tests and a trial run"],
        ["data/results/", ["rows of the matrix before, after, and after", "with a planted regression"], "tests of the figure guard"],
        ["data/stock_changes.csv", ["fake stock and price changes, edges included", "(limits, 0, no price, float noise)"], "band tests"],
        ["tests/", ["4 pytest modules, plain Python, no Spark"], "on every change"],
        ["diagrams/", ["these pictures and diagrams/source/diagrams.py"], "reading the README"],
    ]
    s.table(40, 60, [330, 470, 360], rows, size=12)
    save(s, "06_folder_map.svg")


# ------------------------------------------------------------------ 07 tests

def draw_tests():
    s = Svg(WIDTH, 470, "Tests: each module, what it proves and the fake data it uses")
    rows = [
        ["Module", "What it proves", "Fake data"],
        ["test_perf_change_bands.py", ["every value of a wide sweep lands in exactly one band per group;",
                                       "limits included / excluded; 0 and blank in their own bands;",
                                       "a gap, an overlap, a closed outer end, a missing zero band are refused"],
         ["data/stock_changes.csv (20 rows: limits,", "0, no price, float noise, extremes)"]],
        ["test_perf_export.py", ["the export structure; time per visual and DAX time; the real query",
                                 "(leaf-level filter measures) saved as .dax; ranges; cautious speed-up;",
                                 "the same-moment check"],
         ["data/performance_analyzer/*.json", "(before x2, after x2, a day later)"]],
        ["test_perf_figure_guard.py", ["equal rows in another order pass; a changed figure, a lost or new",
                                       "row, a key twice, other columns fail; blank vs 0 fails; the command",
                                       "line refuses the speed-up when figures differ or were not checked"],
         ["data/results/*.csv (before, after,", "after with a planted regression)"]],
        ["test_perf_model.py", ["every (before) measure has a fast twin; fast ones never call slow ones;",
                                "SUMMARIZE for units; the empty-combination guard; price before the check;",
                                "band tables without relationships"],
         ["fabric/sm_inventory.SemanticModel", "(the TMDL itself)"]],
    ]
    s.table(40, 60, [240, 560, 360], rows, size=12)
    note(s, 40, 410, ["Run:  .venv\\Scripts\\python -m pytest projects/report-performance-tuning/tests",
                      "Plain Python: no Spark session starts, so the whole suite runs in about a second."])
    save(s, "07_tests.svg")


# ------------------------------------------------------------------ 08 real query

def draw_real_query():
    s = Svg(WIDTH, 620, "Why I time the real query: it evaluates the visual's filters at the lowest level first")
    # Left: a summary query
    panel(s, 40, 60, 560, 420, "A summary query (totals only)")
    s.box(70, 100, 500, 90, ["SUMMARIZECOLUMNS ( material_group,", "    \"Stock value\", [Stock Value EUR] )",
                             "the totals per material group only"], kind="existing", size=12.5)
    s.arrow([(320, 190), (320, 228)])
    s.box(70, 230, 500, 80, ["Skips the leaf level", "the band filters and the price columns are", "never asked for at material x plant level"],
          kind="existing", size=12.5)
    s.arrow([(320, 310), (320, 348)])
    s.box(70, 350, 500, 100, ["Not what users wait for", "its time says little about the page,", "so it is never used to quote a timing"],
          kind="existing", size=12.5)
    # Right: real query
    panel(s, 640, 60, 560, 420, "The query the visual really sends (Performance Analyzer export)")
    s.box(670, 100, 500, 90, ["1. __ValueFilterDM0", "filter measures for EVERY material group x", "material x plant, then keep \"= 1\""],
          kind="new", size=12.5)
    s.arrow([(920, 190), (920, 228)])
    s.box(670, 230, 500, 80, ["2. __DS0Core", "the visible columns, price columns included,", "over the rows that passed the filter"],
          kind="new", size=12.5)
    s.arrow([(920, 310), (920, 348)])
    s.box(670, 350, 500, 100, ["3. The true cost", "step 1 runs on every leaf combination:", "that is where the slow measures show up"],
          kind="ok", size=12.5)
    note(s, 40, 530, [
        "Method: save the QueryText of the visual (perf_check --save-queries), run exactly that query on the old and new measures,",
        "and time one column at a time at the lowest level to find the measure that costs the most.",
        "This is how the price columns were found as the main cost of the inventory matrix in the real work.",
        "Timings are only quoted from the real query, before and after at the same moment.",
    ])
    save(s, "08_real_query.svg")


if __name__ == "__main__":
    draw_at_a_glance()
    draw_architecture()
    draw_method()
    draw_data_model()
    draw_band_table()
    draw_measure_patterns()
    draw_folder_map()
    draw_tests()
    draw_real_query()
    print("wrote 9 diagrams to", OUT)
