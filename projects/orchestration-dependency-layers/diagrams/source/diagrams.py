"""Diagrams of the dependency-layered dimension load project, drawn with tools/diagrams/svgkit.py.

    python projects/orchestration-dependency-layers/diagrams/source/diagrams.py

Writes 00_at_a_glance.svg, 01_layers.svg, 02_pipeline_run.svg, 03_snapshot.svg, 04_data_model.svg,
05_folder_map.svg, 06_tests.svg, 07_layering_rounds.svg and 08_plan_checks.svg next to this folder.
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

# The seed control rows of sql/01_meta_dimension_dependency.sql, laid out the way nb_plan_layers places it.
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

    # Control rows -> planner -> plan file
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
                             "The dimension notebooks are not part of this project; the pipelines call them.")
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


# ---------------------------------------------------------------- helpers for tables and entities

TABLE_SIZE = 11.5
TABLE_PAD = 5


def check_table(col_widths, rows, size=TABLE_SIZE, pad=TABLE_PAD, name=""):
    """Warn when a cell text is wider than its column (checklist point 1)."""
    for row in rows:
        for column, (cell, width) in enumerate(zip(row, col_widths)):
            for i, text in enumerate(cell if isinstance(cell, list) else [cell]):
                bold = column == 0 and i == 0
                if text_width(text, size, bold=bold) > width - 2 * pad - 2:
                    print("WARNING: '{}' is about {:.0f}px in a {}px column ({})".format(
                        text, text_width(text, size, bold=bold), width, name))


def table(s, x, y, col_widths, rows, header=True, row_kinds=None, size=12, pad=7):
    """A checked table; returns its height."""
    check_table(col_widths, rows, size, pad, rows[0][0] if rows else "")
    return s.table(x, y, col_widths, rows, size=size, pad=pad, header=header, row_kinds=row_kinds)


def entity(s, x, y, col_widths, lines, rows, kind="new"):
    """A table, view or file: a coloured head (exact name + purpose), then one row per column.

    Example: entity(s, 30, 60, [130, 240], ["meta.dimension", "one row per dimension"], [["is_active", "'X' = on"]])
    Returns (x, y, w, h) of the whole block.
    """
    width = sum(col_widths)
    head_h = len(lines) * 17.5 + 16
    box(s, x, y, width, head_h, lines, kind=kind)
    body_h = table(s, x, y + head_h, col_widths, rows, header=False, size=TABLE_SIZE, pad=TABLE_PAD)
    return (x, y, width, head_h + body_h)


def bottom_of(rect):
    return rect[1] + rect[3]


# ---------------------------------------------------------------- 00 at a glance

def draw_at_a_glance():
    s = Svg(1240, 505, "Dependency-layered dimension load and snapshots at a glance")

    box(s, 30, 95, 210, 100, ["sqldb_meta", "which dimension needs", "which; who owns each", "source table"])
    box(s, 290, 95, 190, 100, ["nb_plan_layers", "checks the control rows,", "then orders the", "dimensions in layers"])
    s.container(525, 60, 500, 175, "pl_load_dimensions: layers one after another")
    layers = [["Layer 1", "4 in parallel"], ["Layer 2", "4 in parallel"], ["Layer 3", "3 in parallel"],
              ["Layer 4", "1 notebook"]]
    for position, lines in enumerate(layers):
        x = 545 + position * 122
        box(s, x, 110, 100, 70, lines, kind="existing")
        if position < len(layers) - 1:
            s.arrow([(x + 100, 145), (x + 120, 145)])
    side_label(s, 545, 200, "the dimension notebooks (not part of this project);")
    side_label(s, 545, 218, "a failed layer stops the later layers and the fact build")
    box(s, 1065, 95, 145, 100, ["build_fact", "only after every", "layer succeeded"])

    s.arrow([(240, 145), (288, 145)])
    badge(s, 264, 145, "1")
    s.arrow([(480, 145), (543, 145)])
    badge(s, 506, 145, "2")
    s.arrow([(1011, 145), (1063, 145)])
    badge(s, 1040, 145, "3")

    s.db(30, 262, 300, 74, ["lh_silver.sap.mard_stock", "one day of SAP stock"])
    box(s, 400, 262, 330, 74, ["nb_write_snapshot", "runs on its own; one day per run,", "written with replaceWhere"])
    box(s, 800, 262, 195, 74, ["stock_daily", "every row of the day"], kind="changed")
    box(s, 1015, 262, 195, 74, ["stock_changes", "only the keys that are", "new, changed or gone"], kind="changed")
    s.arrow([(330, 299), (398, 299)])
    s.arrow([(730, 299), (798, 299)])
    s.arrow([(565, 336), (565, 352), (1112, 352), (1112, 338)])

    promises = [
        ["The order comes from control rows", "a new dimension is a new control row; the", "same rows always give the same plan"],
        ["Clear stops before any load", "a double owner, a missing dependency", "or a cycle stops the run, named"],
        ["A rerun replaces the day", "a snapshot rerun never adds a day twice;", "other days stay as they are"],
    ]
    for position, lines in enumerate(promises):
        box(s, 30 + position * 400, 370, 380, 72, lines, kind="plain")

    numbers_line(s, 480, "Numbers = execution order of pl_load_dimensions: 1 plan, 2 load the layers, "
                         "3 build the fact. The snapshot notebook is a separate run.")
    s.save(OUT / "00_at_a_glance.svg", auto_legend=True)


# ---------------------------------------------------------------- 04 data model

DIMENSION_ROWS = [
    ["dimension_name", "primary key (dim_country)"],
    ["notebook_name", "nb_build_<dimension>"],
    ["notebook_id", "the notebook the child pipeline runs"],
    ["is_active", "'X' = load it, '' = switched off"],
    ["description", "what it holds (Countries, T005)"],
]
DEPENDENCY_ROWS = [
    ["dimension_name", ["primary key, part 1;", "foreign key to meta.dimension"]],
    ["depends_on", ["primary key, part 2; no foreign key:", "it must be an ACTIVE dimension,",
                    "which nb_plan_layers checks"]],
    ["reason", "why, e.g. stores sk_country"],
]
VIEW_ROWS = [
    ["dimension_name", "one row per dependency"],
    ["notebook_name", "from meta.dimension"],
    ["notebook_id", "from meta.dimension, as text"],
    ["depends_on", "'' for a dimension with none"],
    ["is_active", "the planner keeps 'X' only"],
]
OWNER_ROWS = [
    ["owner_pipeline", "primary key, part 1"],
    ["source_system", "primary key, part 2: SYS_A, SYS_B"],
    ["source_table", "primary key, part 3: KNA1, MARA, ..."],
    ["is_active", "'X' = active mapping, '' = off"],
]
PLAN_ROWS = [
    ["layers", "in execution order"],
    ["layers[].layer", "1, 2, 3, ... (from 1)"],
    ["layers[].items", "the dimensions of the layer"],
    ["items[].dimension_name", "e.g. dim_country"],
    ["items[].notebook_name", "e.g. nb_build_dim_country"],
    ["items[].notebook_id", "the notebook to run"],
]
STOCK_KEY_ROWS = [
    ["source_system", "key: SYS_A or SYS_B"],
    ["WERKS", "key: plant"],
    ["MATNR", "key: material"],
    ["LGORT", "key: storage location"],
    ["LABST", "unrestricted stock"],
    ["SPEME", "blocked stock"],
    ["MEINS", "unit of measure"],
]


def draw_data_model():
    s = Svg(1240, 1080, "Data model: control tables, the layer plan and the snapshot tables")

    s.text(30, 62, ["Dimension load: control tables and plan"], size=14, anchor="start", bold_first=True)
    dimension = entity(s, 30, 75, [130, 240], ["meta.dimension", "one row per base dimension and",
                                               "the notebook that builds it"], DIMENSION_ROWS)
    dependency = entity(s, 30, 345, [130, 240], ["meta.dimension_dependency", "one row per 'needs first';",
                                                 "never on itself (a check)"], DEPENDENCY_ROWS)
    view = entity(s, 450, 75, [130, 220], ["meta.v_dimension_dependency", "meta.dimension LEFT JOIN",
                                           "meta.dimension_dependency"], VIEW_ROWS)
    owner = entity(s, 450, 345, [130, 220], ["meta.source_table_owner", "who loads each SAP source table;",
                                             "one active owner per system + table"], OWNER_ROWS)
    planner = box(s, 860, 75, 350, 88, ["nb_plan_layers", "checks the owners, missing dependencies",
                                        "and cycles, then writes the layers", "(step 1 of pl_load_dimensions)"])
    plan = entity(s, 860, 225, [165, 185], ["dimension_layers.json", "lh_gold Files/orchestration; read by",
                                            "the Lookup of pl_load_dimensions"], PLAN_ROWS, kind="ok")

    # meta.dimension_dependency points at meta.dimension
    s.arrow([(215, dependency[1]), (215, bottom_of(dimension) + 2)])
    side_label(s, 205, 300, "dimension_name:", anchor="end")
    side_label(s, 205, 318, "foreign key", anchor="end")
    side_label(s, 225, 300, "depends_on: checked")
    side_label(s, 225, 318, "by nb_plan_layers")
    # Both tables make the view
    s.arrow([(400, 115), (448, 115)])
    s.arrow([(400, 430), (425, 430), (425, 185), (448, 185)])
    # The planner reads the view and the owners
    s.arrow([(800, 105), (858, 105)])
    s.arrow([(800, 430), (830, 430), (830, 140), (858, 140)])
    # The planner writes the plan file
    s.arrow([(1035, 163), (1035, 223)])
    side_label(s, 1045, 198, "writes")

    # Snapshot zone
    s.text(30, 572, ["Snapshots: one day per run of nb_write_snapshot"], size=14, anchor="start",
           bold_first=True)
    source = entity(s, 30, 585, [130, 240], ["lh_silver.sap.mard_stock", "today's batch: one day of SAP stock"],
                    [["data_date", "the day of the data = snapshot day"]] + STOCK_KEY_ROWS, kind="existing")
    writer = box(s, 450, 585, 350, 70, ["nb_write_snapshot", "writes one day to both tables,",
                                        "each time with replaceWhere"])
    daily = entity(s, 450, 715, [130, 220], ["lh_gold.snapshot.stock_daily", "every row of every day"],
                   [["snapshot_date", "the day; one write = one day"]] + STOCK_KEY_ROWS, kind="changed")
    changes = entity(s, 860, 715, [130, 220], ["lh_gold.snapshot.stock_changes",
                                               "only new, changed and gone keys"],
                     [["snapshot_date", "the day the key changed"]] + STOCK_KEY_ROWS +
                     [["is_deleted", "'X' = gone, last values kept"]], kind="changed")

    s.arrow([(400, 620), (448, 620)])
    side_label(s, 405, 612, "reads")
    s.arrow([(625, 655), (625, daily[1] - 2)])
    side_label(s, 635, 690, "writes the day")
    s.arrow([(800, 640), (1000, 640), (1000, changes[1] - 2)])
    side_label(s, 1010, 690, "writes the day's changes")
    s.arrow([(1150, changes[1]), (1150, 605), (802, 605)], dashed=True)
    side_label(s, 960, 598, "reads the state before the day", anchor="middle")

    note(s, 30, bottom_of(changes) + 30, "A dimension depends on another when it stores that dimension's "
                                         "surrogate key (dim_customer stores sk_country). Stock key = "
                                         "source_system, WERKS, MATNR, LGORT.")
    s.h = int(bottom_of(changes) + 50)
    s.save(OUT / "04_data_model.svg", auto_legend=True)


# ---------------------------------------------------------------- 05 folder map

FOLDER_COLS = [300, 520, 300]
FOLDERS = [
    ("sql/  T-SQL for the metadata database sqldb_meta (schema meta)", [
        ["01_meta_dimension_dependency.sql", "dimensions, dependencies, planner view, missing-dependency check",
         "Step 1: the planner reads it"],
        ["02_meta_source_owner.sql", "owner table, double-owner check, enforcement step",
         "Step 1: the ownership check"],
    ]),
    ("fabric/  Fabric items in git format", [
        ["nb_plan_layers.Notebook/", "checks, topological layers, JSON plan", "Step 1"],
        ["pl_load_dimensions.DataPipeline/", "plan, Lookup, sequential layers, failure gate, fact build",
         "Steps 1 to 9"],
        ["pl_load_dimension_layer.DataPipeline/", "the notebooks of one layer in parallel, with retries",
         "Step 4, once per layer"],
        ["nb_build_facts.Notebook/", "stand-in for the fact build: returns a status", "Step 9"],
        ["nb_write_snapshot.Notebook/", "daily and incremental snapshot logic, Delta writes",
         "Snapshot steps 1 to 4"],
    ]),
    ("data/  small fake CSV files shaped like SAP tables (read only by the tests)", [
        ["dimension_dependency_valid.csv", "12 active dimensions, 1 switched off", "Tests of step 1"],
        ["dimension_dependency_cycle.csv", "dim_customer and dim_region need each other", "Tests of step 1"],
        ["dimension_dependency_missing.csv", "an unknown and a switched-off dependency", "Tests of step 1"],
        ["source_table_owner.csv", "two tables with two owners, one switched-off mapping", "Tests of step 1"],
        ["stock_source_today.csv", "one day of stock (2026-03-14), SYS_A and SYS_B", "Tests of snapshot steps"],
        ["stock_daily_history.csv", "two stored days of the daily snapshot", "Tests of snapshot step 3"],
        ["stock_change_history.csv", "change rows of the incremental snapshot", "Tests of snapshot step 4"],
    ]),
    ("tests/  pytest on local PySpark", [
        ["orchestration_sample_data.py", "paths, schemas, a CSV reader that keeps SAP text as text",
         "Every test"],
        ["test_dimension_layers.py", "layering, determinism, cycle and missing-dependency errors",
         "Proves step 1"],
        ["test_source_ownership.py", "double owners; the notebook and the SQL check agree", "Proves step 1"],
        ["test_daily_snapshot.py", "snapshot day, predicate, a rerun replaces the day",
         "Proves snapshot steps 1 to 3"],
        ["test_incremental_snapshot.py", "changed-row detection, a rerun gives the same rows",
         "Proves snapshot step 4"],
        ["test_dimension_pipelines.py", "pipeline structure: sequential, parallel, retries, gate",
         "Proves steps 3 to 9"],
    ]),
    ("Top level, deploy/ and diagrams/", [
        ["README.md", "this guide, section by section", "Reading"],
        ["diagram.md", "the flow as one Mermaid diagram (GitHub renders it)", "Reading"],
        ["deploy/parameter.yml", "fabric-cicd find/replace for the lh_gold id per environment", "Deployment"],
        ["diagrams/*.svg", "the pictures in the README", "Reading"],
        ["diagrams/source/diagrams.py", "draws every picture with tools/diagrams/svgkit.py", "Re-drawing"],
    ]),
]


def draw_folder_map():
    s = Svg(1240, 1300, "Folder map: what each file is, and which step it serves")
    top = 60
    for title, rows in FOLDERS:
        body = [["File or folder", "What it is", "Serves"]] + rows
        height = len(body) * 29
        s.container(30, top, 1180, height + 42, title)
        table(s, 60, top + 30, FOLDER_COLS, body, size=11.5, pad=6)
        top += height + 42 + 16
    note(s, 30, top + 12, "Steps = the numbers in 02_pipeline_run.svg (1 plan, 2 Lookup, 3 for each layer, "
                          "4 run the layer, 5-6 a failed layer, 7 gate, 8 stop, 9 fact build).")
    note(s, 30, top + 34, "Snapshot steps = the numbers in 03_snapshot.svg (1 day, 2 predicate, 3 daily, "
                          "4 incremental).")
    s.h = top + 50
    s.save(OUT / "05_folder_map.svg", auto_legend=True)


# ---------------------------------------------------------------- 06 tests

TEST_ROWS = [
    (["dimension_dependency_*.csv", "valid: 12 active dimensions, 1 switched off",
      "cycle: dim_customer and dim_region need", "each other", "missing: an unknown and a switched-off",
      "dependency"],
     ["test_dimension_layers.py", "nb_plan_layers"],
     ["Layers follow the dependencies", "the seed control rows give 4 layers; every", "dependency sits in an earlier layer;",
      "the switched-off dimension is left out; row", "order never changes the plan; same JSON every",
      "run; cycle and missing errors name them"]),
    (["source_table_owner.csv", "SYS_A.KNA1 and SYS_A.BKPF have two", "active owners; an old SYS_A.LFA1",
      "mapping is switched off; plus", "dimension_dependency_valid.csv"],
     ["test_source_ownership.py", "nb_plan_layers and the SQL check"],
     ["One owner per source table", "both doubles are found; a switched-off", "mapping, or the same table in another",
      "system, is no double; only its own doubles", "block a pipeline; the plan stops on one;",
      "the SQL check query finds the same tables"]),
    (["stock_source_today.csv", "6 rows of 2026-03-14, SYS_A and SYS_B;", "stock_daily_history.csv",
      "2026-03-12 (4 rows), 2026-03-13 (5 rows)"],
     ["test_daily_snapshot.py", "nb_write_snapshot"],
     ["One day written; a rerun replaces it", "the day comes from the data; an empty batch",
      "or two days are refused; the predicate is", "one day, never a timestamp; other days stay;",
      "a rerun changes nothing; a corrected rerun", "replaces; duplicate keys are refused"]),
    (["stock_source_today.csv", "the same 6 rows of 2026-03-14;", "stock_change_history.csv",
      "change rows of 2026-03-10 and 2026-03-12"],
     ["test_incremental_snapshot.py", "nb_write_snapshot"],
     ["Only new, changed and gone keys", "4 rows for 2026-03-14; unchanged keys are",
      "not stored; a rerun gives the same rows and", "table; earlier days stay; the day's state",
      "rebuilds the source; a first day stores every", "row; a gone key that comes back is new"]),
    (["The two pipeline-content.json files", "pl_load_dimensions and", "pl_load_dimension_layer,",
      "read as JSON (no Fabric run)"],
     ["test_dimension_pipelines.py", "plain Python, no Spark"],
     ["The pipelines are wired as drawn", "layers run one after another; each layer",
      "invokes the child pipeline and waits; a failed", "layer skips the later ones; the fact build",
      "waits for the gate; a layer's notebooks run", "in parallel, bounded, with retries"]),
]


def draw_tests():
    s = Svg(1240, 1100, "How it is tested: fake data, test module, what it proves")

    box(s, 30, 60, 1180, 88, ["tests/orchestration_sample_data.py and the repository conftest.py",
                              "read_sap_csv reads data/*.csv the way SAP extracts arrive: text stays text (MATNR keeps "
                              "its leading zeros) and blanks are '', with typed dates",
                              "and quantities for the stock files. The repository conftest.py starts one local Spark "
                              "session and loads the notebooks' functions,",
                              "skipping the cells marked # fabric-only (metadata reads, notebookutils, Delta writes)."],
        kind="plain")

    s.text(30, 182, ["Fake data it uses"], size=13, anchor="start", bold_first=True)
    s.text(460, 182, ["Test module"], size=13, anchor="start", bold_first=True)
    s.text(790, 182, ["What it proves"], size=13, anchor="start", bold_first=True)

    top = 195
    for data_lines, module_lines, proof_lines in TEST_ROWS:
        box(s, 30, top, 380, 125, data_lines, kind="existing")
        box(s, 460, top + 27, 280, 70, module_lines)
        box(s, 790, top, 420, 125, proof_lines, kind="ok")
        s.arrow([(410, top + 62), (458, top + 62)])
        s.arrow([(740, top + 62), (788, top + 62)])
        top += 145

    box(s, 30, top + 5, 1180, 70, ["Run from the repository root",
                                   r".venv\Scripts\python -m pytest projects/orchestration-dependency-layers/tests",
                                   "Local PySpark only: no Fabric, no metadata database; the pipeline JSON is checked "
                                   "for structure only."], kind="plain")
    s.h = top + 95
    s.save(OUT / "06_tests.svg", auto_legend=True)


# ---------------------------------------------------------------- 07 layering rounds

NODE_W, NODE_H = 220, 50
ROUNDS = [
    ["Round", "Placed before the round", "Still waiting", "Ready now = the next layer"],
    ["1", "none", "all five", "dim_country, dim_currency (they need nothing)"],
    ["2", "dim_country, dim_currency", ["dim_company_code, dim_customer,", "dim_region"],
     ["dim_company_code, dim_region", "(dim_customer still waits for dim_region)"]],
    ["3", ["dim_country, dim_currency,", "dim_company_code, dim_region"], "dim_customer", "dim_customer"],
    ["end", "all five", "none", "the plan: 3 layers, names sorted in each"],
]


def node(s, x, y, lines):
    return box(s, x, y, NODE_W, NODE_H, lines, kind="existing")


def draw_layering_rounds():
    s = Svg(1240, 900, "How nb_plan_layers builds the layers: rounds of ready dimensions")

    # A small example graph
    s.text(30, 75, ["Example: five dimensions and what each one needs"], size=13, anchor="start", bold_first=True)
    node(s, 70, 100, ["dim_country", "needs nothing"])
    node(s, 340, 100, ["dim_currency", "needs nothing"])
    node(s, 70, 220, ["dim_region", "needs dim_country"])
    node(s, 340, 220, ["dim_company_code", "needs dim_country, dim_currency"])
    node(s, 70, 340, ["dim_customer", "needs dim_country, dim_region"])
    s.arrow([(180, 150), (180, 218)])
    s.arrow([(180, 270), (180, 338)])
    s.arrow([(70, 125), (45, 125), (45, 365), (68, 365)])
    s.arrow([(450, 150), (450, 218)])
    s.arrow([(290, 125), (315, 125), (315, 245), (338, 245)])
    note(s, 30, 425, "Arrow = loaded before: the dimension at the arrow head stores")
    note(s, 30, 443, "the surrogate key of the one at its tail.")
    note(s, 30, 469, "The seed control rows of this project give 4 layers (01_layers.svg).")

    # The algorithm
    s.container(610, 55, 600, 550, "build_layers, after the checks of 08_plan_checks", title_x=760)
    box(s, 640, 88, 320, 68, ["Start", "remaining: every active dimension;", "placed: none"])
    badge(s, 640, 88, "1")
    s.arrow([(800, 156), (800, 178)])
    box(s, 640, 180, 320, 70, ["ready_dimensions", "the remaining dimensions whose", "dependencies are all placed, by name"])
    badge(s, 640, 180, "2")
    s.arrow([(800, 250), (800, 266)])
    s.decision(800, 300, 260, 64, ["Anything ready?"])
    red_arrow(s, [(930, 300), (998, 300)])
    side_label(s, 964, 292, "no", color=FAIL_COLOR, anchor="middle")
    box(s, 1000, 255, 195, 92, ["DependencyCycleError", "No dimension can run", "next. Still waiting:",
                                "<names>"], kind="error")
    s.arrow([(800, 332), (800, 363)])
    side_label(s, 810, 352, "yes")
    box(s, 640, 365, 320, 70, ["Place the layer", "append it as the next layer; move", "it from remaining to placed"])
    badge(s, 640, 365, "3")
    s.arrow([(800, 435), (800, 451)])
    s.decision(800, 485, 260, 64, ["Any dimension left?"])
    s.arrow([(670, 485), (622, 485), (622, 215), (638, 215)])
    side_label(s, 650, 477, "yes")
    s.arrow([(800, 517), (800, 538)])
    side_label(s, 810, 532, "no")
    box(s, 640, 540, 320, 50, ["Layers done", "layer 1 = the first round, and so on"], kind="ok")

    # The rounds for the example
    s.text(30, 645, ["The rounds for the example"], size=13, anchor="start", bold_first=True)
    table(s, 30, 658, [80, 300, 340, 460], ROUNDS, row_kinds=["plain", "plain", "plain", "ok"])

    numbers_line(s, 872, "Numbers = execution order inside build_layers; steps 2 and 3 repeat once per round "
                         "(one round = one layer).")
    s.h = 885
    s.save(OUT / "07_layering_rounds.svg", auto_legend=True)


# ---------------------------------------------------------------- 08 plan checks

def draw_plan_checks():
    s = Svg(1240, 900, "nb_plan_layers: the checks that stop a run before any dimension loads")

    s.container(30, 55, 540, 665, "build_plan_json, in execution order")
    steps = [
        (95, ["check_single_owner", "meta.source_table_owner: no source table of",
              "this pipeline may have a second active owner"]),
        (200, ["build_dependency_map", "active dimensions only (is_active 'X');",
               "a blank depends_on = no dependency"]),
        (305, ["check_no_missing_dependencies", "every depends_on must be an active",
               "dimension of the control rows"]),
        (410, ["check_no_cycle", "depth-first walk: a dimension met again on",
               "the current path closes a cycle"]),
        (515, ["build_layers", "rounds of ready dimensions",
               "(07_layering_rounds.svg)"]),
        (620, ["layers_to_plan and plan_to_json", "layers numbered from 1, each item with its",
               "notebook; sorted keys: the same text every run"]),
    ]
    for number, (top, lines) in enumerate(steps, start=1):
        box(s, 55, top, 480, 72, lines)
        badge(s, 55, top, str(number))
        if number < len(steps):
            s.arrow([(295, top + 72), (295, top + 103)])
            label = "passes" if number in (1, 3, 4, 5) else None
            if label:
                side_label(s, 305, top + 93, label)

    errors = [
        (80, 102, ["DoubleOwnerError", "source_table_owner.csv: SYS_A.KNA1 is still mapped to an old pipeline",
                   "\"Source tables with more than one owner:",
                   "SYS_A.KNA1 is owned by pl_load_dimensions, pl_load_legacy_masterdata\"",
                   "The SYS_A.BKPF double belongs to two other pipelines: it does not stop this one."]),
        (290, 104, ["MissingDependencyError", "dimension_dependency_missing.csv",
                   "\"dim_customer depends on dim_customer_group_legacy, which is not an active dimension",
                   "dim_material depends on dim_material_type, which is not an active dimension\"",
                   "The first one is switched off (is_active ''); the second one has no control row."]),
        (404, 84, ["DependencyCycleError", "dimension_dependency_cycle.csv: dim_customer and dim_region need each other",
                   "\"Dependency cycle (A -> B means A needs B first):",
                   "dim_customer -> dim_region -> dim_customer\""]),
        (514, 74, ["DependencyCycleError (safety net)", "only if the checks above were skipped:",
                   "\"No dimension can run next. Still waiting: ...\""]),
    ]
    for top, height, lines in errors:
        box(s, 620, top, 590, height, lines, kind="error")
        middle = top + height / 2
        red_arrow(s, [(535, middle), (618, middle)])
        side_label(s, 576, middle - 8, "fails", color=FAIL_COLOR, anchor="middle")

    box(s, 620, 620, 590, 72, ["dimension_layers.json", "written to lh_gold Files/orchestration and returned as the",
                               "notebook's exit value; the Lookup of pl_load_dimensions reads it"], kind="ok")
    s.arrow([(535, 656), (618, 656)])

    box(s, 30, 745, 1180, 72, ["What the pipeline does with an error",
                               "plan_dimension_layers fails (after 1 retry), so pl_load_dimensions stops before the "
                               "Lookup: no dimension loads and the fact build does not start.",
                               "The SQL scripts hold the missing-dependency and double-owner checks as queries, so a "
                               "person can see them before a run; fix the control rows, then run again."], kind="plain")

    numbers_line(s, 850, "Numbers = execution order inside nb_plan_layers; the first check that fails stops it.")
    s.h = 865
    s.save(OUT / "08_plan_checks.svg", auto_legend=True)


if __name__ == "__main__":
    draw_at_a_glance()
    draw_layers()
    draw_pipeline_run()
    draw_snapshot()
    draw_data_model()
    draw_folder_map()
    draw_tests()
    draw_layering_rounds()
    draw_plan_checks()
    print("Written to", OUT)

