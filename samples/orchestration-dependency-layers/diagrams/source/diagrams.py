"""Diagrams of the dependency-layered dimension load sample, drawn with tools/diagrams/svgkit.py.

    python samples/orchestration-dependency-layers/diagrams/source/diagrams.py

Writes 01_layers.svg, 02_pipeline_run.svg and 03_snapshot.svg next to this folder.
Rules and checklist: tools/diagrams/README.md.
"""
import sys
from pathlib import Path

# source -> diagrams -> orchestration-dependency-layers -> samples -> repository root
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools" / "diagrams"))
from svgkit import Svg  # noqa: E402

OUT = Path(__file__).resolve().parents[1]
FAIL_COLOR = "#c62828"
LINE_COLOR = "#455a64"


# ---------------------------------------------------------------- small helpers

def text_width(line, size, bold=False):
    """Rough width of a line in Segoe UI, to warn before a text leaves its box.

    Example: text_width("nb_plan_layers", 12.5, bold=True) -> about 102
    """
    return len(line) * size * (0.58 if bold else 0.53)


def box(s, x, y, w, h, lines, kind="new", size=12.5):
    """A box whose first line is the item name; warns when a line or the block does not fit."""
    for i, line in enumerate(lines):
        width = text_width(line, size, bold=(i == 0))
        if width > w - 14:
            print("WARNING: '{}' is about {:.0f}px in a {}px box".format(line, width, w))
    if len(lines) * (size + 5) + 10 > h:
        print("WARNING: {} lines do not fit a {}px high box ('{}')".format(len(lines), h, lines[0]))
    return s.box(x, y, w, h, lines, kind=kind, size=size)


def badge(s, cx, cy, label, failure=False):
    """A numbered circle: the step's place in the execution order (red = runs only on failure)."""
    fill = FAIL_COLOR if failure else "#37474f"
    radius = 11 if len(label) == 1 else 13
    s.parts.append('<circle cx="{}" cy="{}" r="{}" fill="{}" stroke="#ffffff" stroke-width="1.5"/>'
                   .format(cx, cy, radius, fill))
    s.text(cx, cy + 4.3, [label], size=12 if len(label) == 1 else 11, color="#ffffff", bold_first=True)


def fail_arrow(s, points):
    """A dashed red arrow for a failure path, with a red head."""
    # Step 1: the red arrow head, defined once per picture.
    if not any("arrowred" in part for part in s.parts):
        s.parts.append('<defs><marker id="arrowred" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" '
                       'markerHeight="8" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{}"/>'
                       '</marker></defs>'.format(FAIL_COLOR))
    # Step 2: the dashed line, pointed at the red head.
    s.arrow(points, dashed=True, color=FAIL_COLOR)
    s.parts[-1] = s.parts[-1].replace("url(#arrow)", "url(#arrowred)")


def red_arrow(s, points):
    """A solid red arrow (a failure branch), with a red head."""
    fail_arrow(s, points)
    s.parts[-1] = s.parts[-1].replace(' stroke-dasharray="5 4"', "")


def line(s, points):
    """A plain connector without a head, for two paths that join."""
    d = "M" + " L".join("{},{}".format(px, py) for px, py in points)
    s.parts.append('<path d="{}" fill="none" stroke="{}" stroke-width="1.6"/>'.format(d, LINE_COLOR))


def side_label(s, x, y, text, color=LINE_COLOR, anchor="start"):
    """A label next to an arrow."""
    s.text(x, y, [text], size=11.5, color=color, anchor=anchor)


def numbers_line(s, y, text):
    """The legend line that says the numbers are the execution order."""
    badge(s, 42, y - 4, "1")
    s.text(60, y, [text], size=12, anchor="start", color="#37474f")


def note(s, x, y, text):
    s.text(x, y, [text], size=12, anchor="start", color="#37474f")


# ---------------------------------------------------------------- 01 layers

# The seed config of sql/01_meta_dimension_dependency.sql, laid out the way nb_plan_layers places it.
LAYERS = [
    ("Layer 1: no dependencies; 4 notebooks in parallel", [
        ["dim_country", "needs nothing"],
        ["dim_currency", "needs nothing"],
        ["dim_material_group", "needs nothing"],
        ["dim_unit_of_measure", "needs nothing"]]),
    ("Layer 2: needs layer 1 only; 4 notebooks in parallel", [
        ["dim_company_code", "needs dim_country (L1),", "dim_currency (L1)"],
        ["dim_material", "needs dim_material_group (L1),", "dim_unit_of_measure (L1)"],
        ["dim_plant", "needs dim_country (L1)"],
        ["dim_region", "needs dim_country (L1)"]]),
    ("Layer 3: needs layers 1 and 2; 3 notebooks in parallel", [
        ["dim_customer", "needs dim_country (L1),", "dim_region (L2)"],
        ["dim_supplier", "needs dim_country (L1),", "dim_region (L2)"],
        ["dim_work_center", "needs dim_plant (L2)"]]),
    ("Layer 4: needs layers 2 and 3; 1 notebook", [
        ["dim_production_order", "needs dim_material (L2),", "dim_plant (L2), dim_work_center (L3)"]]),
]
BAND_TOP, BAND_H, BAND_GAP = 200, 124, 40
BOX_W, BOX_GAP = 270, 20


def draw_layers():
    s = Svg(1240, 910, "From dependencies to layers: what can run together, and in which order")

    # Config -> planner -> plan file
    box(s, 30, 60, 360, 92, ["meta.v_dimension_dependency", "one row per dependency:",
                             "dimension_name, notebook_id,", "depends_on, is_active"])
    box(s, 440, 60, 360, 92, ["nb_plan_layers", "each round takes every dimension whose",
                              "dependencies sit in earlier layers;", "names sorted: the same plan every run"])
    box(s, 850, 60, 360, 92, ["dimension_layers.json", "in lh_gold Files/orchestration:",
                              "the layers in order, with the", "notebook of each dimension"], kind="ok")
    s.arrow([(390, 106), (438, 106)])
    s.arrow([(800, 106), (848, 106)])
    s.arrow([(1030, 152), (1030, 198)])
    side_label(s, 1020, 180, "read by pl_load_dimensions", anchor="end")

    # One dashed band per layer, top to bottom in execution order
    for number, (title, dimensions) in enumerate(LAYERS):
        top = BAND_TOP + number * (BAND_H + BAND_GAP)
        s.container(30, top, 1180, BAND_H, title)
        for position, lines in enumerate(dimensions):
            box(s, 50 + position * (BOX_W + BOX_GAP), top + 36, BOX_W, 76, lines, kind="existing")
        if number < len(LAYERS) - 1:
            s.arrow([(620, top + BAND_H), (620, top + BAND_H + BAND_GAP)])
            side_label(s, 632, top + BAND_H + 25,
                       "layer {} starts when every notebook of layer {} succeeded".format(number + 2, number + 1))

    bottom = BAND_TOP + len(LAYERS) * (BAND_H + BAND_GAP) - BAND_GAP
    note(s, 30, bottom + 30, "Lx = the layer of that dependency. A dimension sits one layer after the last "
                             "dimension it needs, because it stores that dimension's surrogate key.")
    note(s, 30, bottom + 52, "Not planned: dim_customer_group_legacy is switched off (is_active = ''). "
                             "The dimension notebooks are not part of this sample; the pipelines call them.")
    numbers_line(s, bottom + 80, "Layer numbers = execution order: layers run one after another; "
                                 "the notebooks of one layer run in parallel, at most 4 at once.")
    s.save(OUT / "01_layers.svg", auto_legend=True)


# ---------------------------------------------------------------- 02 pipeline run

def draw_parent(s):
    """pl_load_dimensions: plan, lookup, sequential layers, gate, fact build."""
    s.container(30, 60, 730, 905, "pl_load_dimensions (parent pipeline, one run at a time)")

    # 1 plan
    box(s, 120, 95, 360, 88, ["plan_dimension_layers", "runs nb_plan_layers: one owner per source",
                              "table, no missing dependency, no cycle;", "writes dimension_layers.json; 1 retry"])
    badge(s, 120, 95, "1")
    red_arrow(s, [(480, 139), (538, 139)])
    side_label(s, 509, 131, "fails", color=FAIL_COLOR, anchor="middle")
    box(s, 540, 93, 205, 92, ["Run fails, nothing loads", "the error names the double",
                              "owner, the missing", "dependency or the cycle"], kind="error")

    # 2 lookup
    s.arrow([(300, 183), (300, 213)])
    side_label(s, 310, 203, "succeeded")
    box(s, 120, 215, 360, 52, ["lookup_dimension_layers", "reads the plan file: the layers in order"])
    badge(s, 120, 215, "2")

    # 3 for each layer
    s.container(50, 300, 700, 415, "for_each_layer: one layer after another", title_x=345)
    badge(s, 329, 315, "3")
    s.arrow([(300, 267), (300, 328)])
    s.decision(300, 375, 360, 90, ["if_earlier_layers_succeeded", "layer_failed still false?"])
    red_arrow(s, [(480, 375), (538, 375)])
    side_label(s, 509, 367, "no", color=FAIL_COLOR, anchor="middle")
    box(s, 540, 345, 195, 60, ["Layer skipped", "an earlier layer failed"], kind="error")
    s.arrow([(300, 420), (300, 448)])
    side_label(s, 310, 440, "yes")

    # 4 run the layer (child pipeline)
    box(s, 120, 450, 360, 70, ["run_layer", "invokes pl_load_dimension_layer with",
                               "layer_no and items; waits for the end"])
    badge(s, 120, 450, "4")

    # 5, 6 after a failed layer
    red_arrow(s, [(300, 520), (300, 558)])
    side_label(s, 310, 545, "child run failed", color=FAIL_COLOR)
    box(s, 120, 560, 360, 52, ["mark_layer_failed", "sets layer_failed = true"], kind="error")
    badge(s, 120, 560, "5", failure=True)
    red_arrow(s, [(300, 612), (300, 643)])
    box(s, 120, 645, 360, 52, ["remember_failed_layer", "keeps the layer number for the message"], kind="error")
    badge(s, 120, 645, "6", failure=True)

    # Next iteration: after a layer that succeeded, and after steps 5-6
    line(s, [(120, 485), (75, 485)])
    s.arrow([(120, 671), (75, 671), (75, 375), (118, 375)])
    side_label(s, 83, 427, "next layer")

    # 7 gate, 8 stop, 9 fact
    s.arrow([(300, 715), (300, 748)])
    side_label(s, 310, 737, "every layer had its turn")
    s.decision(300, 795, 300, 90, ["if_a_layer_failed", "layer_failed = true?"])
    badge(s, 200, 770, "7")
    red_arrow(s, [(450, 795), (538, 795)])
    side_label(s, 494, 787, "yes", color=FAIL_COLOR, anchor="middle")
    box(s, 540, 760, 205, 70, ["stop_before_fact_build", "fails the run and names",
                               "the failed layer"], kind="error")
    badge(s, 540, 760, "8", failure=True)
    s.arrow([(300, 840), (300, 873)])
    side_label(s, 310, 862, "no")
    box(s, 120, 875, 360, 70, ["build_fact", "runs nb_build_facts only after every",
                               "layer succeeded; 1 retry"])
    badge(s, 120, 875, "9")


def draw_child(s):
    """pl_load_dimension_layer: the notebooks of one layer in parallel."""
    s.container(790, 420, 420, 545, "pl_load_dimension_layer (child pipeline)", title_x=830)
    badge(s, 814, 436, "4")
    s.container(805, 460, 390, 270, "for_each_dimension: parallel, at most 4 at once")
    box(s, 825, 500, 350, 92, ["run_dimension_notebook", "one per dimension of the layer: runs",
                               "@item().notebook_id; 2 retries 3 min", "apart; 1 hour timeout"])
    note(s, 825, 618, "Layer 2, for example:")
    for position, name in enumerate(["dim_company_code", "dim_material", "dim_plant", "dim_region"]):
        box(s, 825 + (position % 2) * 180, 628 + (position // 2) * 50, 170, 40, [name], kind="existing")

    s.arrow([(1000, 730), (1000, 758)])
    side_label(s, 1010, 750, "every notebook done")
    s.decision(1000, 805, 320, 90, ["Every notebook", "succeeded after retries?"])
    s.arrow([(840, 805), (820, 805), (820, 868)])
    side_label(s, 812, 797, "yes", anchor="middle")
    red_arrow(s, [(1160, 805), (1180, 805), (1180, 868)])
    side_label(s, 1183, 797, "no", color=FAIL_COLOR, anchor="middle")
    box(s, 800, 870, 195, 74, ["Child run succeeds", "the parent goes on", "to the next layer"], kind="ok")
    box(s, 1005, 870, 195, 74, ["Child run fails", "a notebook still failed", "after its retries"], kind="error")


def draw_pipeline_run():
    s = Svg(1240, 1015, "pl_load_dimensions: layers in sequence, dimensions in parallel")
    draw_parent(s)
    draw_child(s)
    # Drawn last: the child frame would cover it otherwise.
    s.arrow([(480, 485), (770, 485), (770, 545), (823, 545)])
    side_label(s, 625, 479, "one child run per layer", anchor="middle")
    numbers_line(s, 995, "Numbers = execution order. 4 runs the child pipeline once per layer; "
                         "5 and 6 run only after a failed layer; 8 or 9 runs, never both.")
    s.save(OUT / "02_pipeline_run.svg", auto_legend=True)


# ---------------------------------------------------------------- 03 snapshot

DAILY_COLS = [110, 60, 400]
CHANGE_COLS = [100, 230, 240]


def caption(s, x, y, text):
    s.text(x, y, [text], size=12.5, anchor="start", color="#263238", bold_first=True)


def draw_snapshot():
    s = Svg(1240, 820, "nb_write_snapshot: one day at a time, a rerun replaces the day")

    # Source and steps
    s.db(30, 56, 570, 74, ["lh_silver.sap.mard_stock",
                           "today's batch: one day of SAP stock (MARD fields), 6 rows"], kind="existing")
    s.container(30, 150, 570, 517, "nb_write_snapshot")
    s.arrow([(225, 130), (225, 188)])
    box(s, 60, 190, 330, 70, ["pick_snapshot_date", "the day of the data, not the run day:", "2026-03-14"])
    badge(s, 60, 190, "1")
    fail_arrow(s, [(390, 225), (428, 225)])
    box(s, 430, 188, 155, 74, ["Stops, no write", "the batch is empty", "or holds two days"], kind="error")
    s.arrow([(225, 260), (225, 293)])
    box(s, 60, 295, 330, 70, ["replace_where_predicate", "limits each write to that day:",
                              "snapshot_date = '2026-03-14'"])
    badge(s, 60, 295, "2")
    s.arrow([(225, 365), (225, 398)])
    box(s, 60, 400, 330, 88, ["build_daily_snapshot", "every row of the day (6 rows), written",
                              "with replaceWhere; refuses a key twice"])
    badge(s, 60, 400, "3")
    s.arrow([(225, 488), (225, 521)])
    box(s, 60, 523, 330, 124, ["build_incremental_snapshot", "state before the day: latest row per",
                               "key up to 2026-03-13; keeps new,", "changed and gone keys (4 rows),",
                               "written with replaceWhere"])
    badge(s, 60, 523, "4")

    # Daily snapshot table: the 2026-03-14 row is level with step 3
    caption(s, 640, 319, "lh_gold.snapshot.stock_daily: every row of every day")
    s.table(640, 329, DAILY_COLS, [
        ["snapshot_date", "rows", "this run"],
        ["2026-03-12", "4", "not touched"],
        ["2026-03-13", "5", "not touched"],
        ["2026-03-14", "6", "written; a rerun replaces these 6 rows, never adds 6 more"]],
        row_kinds=["plain", "plain", "changed"])
    s.arrow([(390, 456), (638, 456)])

    # Incremental snapshot table: the 2026-03-14 rows are level with step 4
    caption(s, 640, 490, "lh_gold.snapshot.stock_changes: only the rows that changed")
    s.table(640, 500, CHANGE_COLS, [
        ["snapshot_date", "stock key", "stored because"],
        ["2026-03-10", "5 keys", "first day: every key"],
        ["2026-03-12", "2 keys", "changed on that day"],
        ["2026-03-14", "SYS_A, PL01, ...100023, 0001", "changed: LABST 110 to 120"],
        ["2026-03-14", "SYS_A, PL01, ...100051, 0001", "new key"],
        ["2026-03-14", "SYS_B, PL02, ...200011, 0001", "changed: LABST 1 to 0"],
        ["2026-03-14", "SYS_B, PL02, ...200099, 0001", "gone: is_deleted = 'X', last values"]],
        row_kinds=["plain", "plain", "changed", "changed", "changed", "changed"])
    s.arrow([(390, 615), (638, 615)])
    note(s, 640, 752, "stock key = source system, plant, material, storage location.")
    note(s, 640, 770, "The 3 keys of 2026-03-14 that did not change are not stored again.")

    box(s, 640, 150, 570, 135, [
        "Why a rerun is safe",
        "replaceWhere rewrites only the rows of snapshot_date = the day:",
        "other days stay as they are, and a corrected rerun also drops",
        "the rows it no longer finds.",
        "Changes are measured against the state before the day (up to",
        "2026-03-13), so a rerun of 2026-03-14 finds the same 4 rows."], kind="plain")

    numbers_line(s, 800, "Numbers = execution order inside nb_write_snapshot.")
    s.save(OUT / "03_snapshot.svg", auto_legend=True)


if __name__ == "__main__":
    draw_layers()
    draw_pipeline_run()
    draw_snapshot()
    print("Written to", OUT)
