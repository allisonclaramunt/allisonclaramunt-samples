"""Draw the diagrams of the profitability cost-mapping project as SVG files.

    python projects/sap-profitability-cost-mapping/diagrams/source/diagrams.py
    python tools/diagrams/render_png.py projects/sap-profitability-cost-mapping/diagrams/*.svg

Writes, next to this folder:
    00_at_a_glance.svg    before and after the fix: columns picked by name vs by SAP field code
    01_architecture.svg   the layers, the control tables, the pipeline and the reconciliation
    02_run.svg            one run of pl_refresh_profitability, step by step
    03_field_lookup.svg   how one KPI field is found, the three rules, and the rename field by field
    04_data_model.svg     the control tables, the coverage view and the Gold fact
    05_folder_map.svg     every folder and file, and when it is used
    06_tests.svg          each test module, what it proves and the data it uses
    07_reconcile.svg      the reconciliation: self-test with planted faults, then before vs after
    08_margins.svg        one SYS_B row of the data: from SAP value fields to the margins

Colours, rules and the checklist: tools/diagrams/README.md.
"""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools" / "diagrams"))

import svgkit  # noqa: E402
from svgkit import Svg  # noqa: E402

# This repository's items are called projects in every visible text
svgkit.LEGEND_NAMES["new"] = "Built in this project"

OUT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).resolve().parents[2] / "data"
WIDTH = 1240
RED = "#c62828"


# ------------------------------------------------------------------ small helpers

def panel(s, x, y, w, h, title):
    """A solid light panel for a loop inside the pipeline frame, with its title top left."""
    s.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="#f1f4f6" '
                   f'stroke="#b0bec5" stroke-width="1.2"/>')
    s.text(x + 14, y + 20, [title], size=12, color="#455a64", anchor="start", bold_first=True)


def note(s, x, y, lines, size=12.5):
    """Plain explanation lines, left aligned."""
    s.text(x, y, lines, size=size, color="#37474f", anchor="start")


def caption(s, x, y, text):
    """A bold caption above a table."""
    s.text(x, y, [text], size=12.5, color="#37474f", anchor="start", bold_first=True)


def read_csv(name):
    with open(DATA / name, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


# ------------------------------------------------------------------ 00 at a glance

def lane(s, y, title, boxes, kinds):
    """A lane of four boxes joined by arrows, inside a dashed frame."""
    s.container(300, y, 910, 170, title, title_x=320)
    xs = [320, 545, 770, 995]
    for n, (x, lines, kind) in enumerate(zip(xs, boxes, kinds)):
        s.box(x, y + 42, 195, 108, lines, kind=kind, size=12)
        if n:
            s.arrow([(xs[n - 1] + 195, y + 96), (x - 2, y + 96)])
    return y + 42, y + 150


def draw_at_a_glance():
    s = Svg(WIDTH, 710, "Before and after: cost fields picked by name, then by SAP field code")
    s.box(30, 60, 240, 96, ["Control rows regenerated", "meta.column_map gives the", "SYS_B value fields new long names:",
                            "material_costs_VV216 -> not_set_VV216"], kind="existing", size=11.5)
    s.arrow([(150, 156), (150, 300)])
    s.db(30, 302, 240, 150, ["lh_silver (SYS_B)", "rename only, from the", "control rows:", "raw_material_other_VV210,",
                             "not_set_VV211 ... not_set_VV219,", "material_semi_finished_VV220"], kind="existing", size=11.5)
    top_a, _ = lane(s, 60, "Before the fix: columns picked by NAME",
                    [["Old calculation", "adds every column whose", "name starts with", "material_costs_"],
                     ["The rename reaches it", "the name filter now", "matches no column"],
                     ["Nothing signals it", "no warning, no error,", "the run ends green"],
                     ["Material costs = 0", "on every SYS_B row:", "material margin", "= sales"]],
                    ["existing", "error", "error", "error"])
    top_b, bottom_b = lane(s, 300, "After the fix: columns picked by SAP FIELD CODE",
                           [["Shared transformation", "finds each field of", "meta.kpi_field by the", "code at the end: _VV216"],
                            ["Three rules", "empty value = 0", "missing field = warning", "two columns = error"],
                            ["All 11 fields found", "VV210 ... VV220,", "whatever the long", "name says"],
                            ["Material costs back", "-(VV210 + ... + VV220),", "margins built on it"]],
                           ["new", "new", "new", "ok"])
    s.arrow([(270, 350), (285, 350), (285, top_a + 54), (318, top_a + 54)])
    s.arrow([(270, 400), (285, 400), (285, top_b + 54), (318, top_b + 54)])
    s.box(320, 520, 870, 84, ["nb_reconcile_snapshots: before vs after, every column and every row",
                              "only SYS_B material costs and the margins built on them moved, each margin by exactly that change;",
                              "SYS_A identical in every column. It first proves itself by finding five planted faults."],
          kind="new", size=12)
    s.arrow([(1092, bottom_b), (1092, 518)])
    note(s, 30, 650, ["Same data, same control rows, same Gold columns: only the way the code finds its columns changed.",
                      "The SAP field code at the end of a Silver name never changes; the long name in front of it can,",
                      "whenever the control rows are regenerated."])
    s.save(str(OUT / "00_at_a_glance.svg"), auto_legend=True)


# ------------------------------------------------------------------ 01 architecture

def draw_architecture():
    s = Svg(WIDTH, 820, "Profitability data from two SAP source systems: layers, control tables and checks")
    x, w = 300, 380
    cx = x + w / 2
    s.box(x, 60, w, 76, ["Two SAP source systems", "SYS_A: CE1OC01, SYS_B: CE1OC02", "CO-PA line items, value fields VVxxx"],
          kind="existing", size=12.5)
    s.arrow([(cx, 136), (cx, 168)])
    s.db(x, 170, w, 84, ["Bronze", "one Delta table per SAP table,", "every source column"], kind="existing", size=12.5)
    s.arrow([(cx, 254), (cx, 288)])
    s.db(x, 290, w, 84, ["lh_silver", "rename only: <long name>_<SAP field>,", "from meta.column_map"], kind="existing", size=12.5)
    s.arrow([(cx, 374), (cx, 408)])
    s.box(x, 410, w, 96, ["nb_transform_profitability", "the shared transformation, once per SAP system:",
                          "KPIs picked by SAP field code from", "meta.kpi_field, then the margins"], kind="new", size=12.5)
    s.arrow([(cx, 506), (cx, 538)])
    s.db(x, 540, w, 84, ["lh_gold: gold.fact_profitability", "both SAP systems, every Silver column,", "KPIs and margins"],
         kind="new", size=12.5)
    s.arrow([(cx, 624), (cx, 658)])
    s.box(x, 660, w, 60, ["Profitability model and report", "read the fact; not part of this project"], kind="ok", size=12.5)

    s.box(30, 410, 230, 96, ["pl_refresh_profitability", "runs the steps in order:", "snapshot, transform,", "reconcile (see 02_run)"],
          kind="new", size=12)
    s.arrow([(260, 458), (298, 458)], dashed=True, label="runs", label_at=(279, 458))

    s.db(820, 120, 380, 140, ["sqldb_meta: control tables", "meta.load_table: the SAP systems and tables",
                              "meta.column_map: Silver name per SAP column", "meta.kpi_field: SAP fields of each KPI,",
                              "with their sign"], kind="new", size=12)
    s.arrow([(860, 260), (860, 320), (682, 320)], dashed=True, label="column map", label_at=(770, 320))
    s.arrow([(1010, 260), (1010, 450), (682, 450)], dashed=True, label="KPI fields", label_at=(846, 450))
    s.box(820, 540, 380, 84, ["nb_reconcile_snapshots", "before vs after, column by column and", "row by row; self-test with planted faults"],
          kind="new", size=12.5)
    s.arrow([(682, 582), (818, 582)], dashed=True, label="snapshots", label_at=(750, 582))
    s.db(820, 660, 380, 70, ["Snapshot files", "before and after, one folder per run"], kind="changed", size=12.5)
    s.arrow([(1010, 624), (1010, 658)])

    note(s, 30, 780, ["Solid arrows: data flow.  Dashed arrows: what the pipeline runs and what the notebooks read."])
    s.save(str(OUT / "01_architecture.svg"), auto_legend=True)


# ------------------------------------------------------------------ 02 run

def draw_run():
    s = Svg(WIDTH, 1020, "One run of pl_refresh_profitability: snapshot, transform per SAP system, reconcile")
    s.container(30, 52, 1180, 900, "pl_refresh_profitability: one run at a time")
    sx, sw = 420, 400
    cx = sx + sw / 2
    s.box(sx, 90, sw, 64, ["1. lkp_source_systems", "the SAP systems and Silver tables of the load group"], kind="new", size=12.5)
    s.arrow([(cx, 154), (cx, 180)])
    s.box(sx, 182, sw, 64, ["2. lkp_kpi_fields", "every control row of meta.kpi_field"], kind="new", size=12.5)
    s.arrow([(cx, 246), (cx, 272)])
    s.box(sx, 274, sw, 64, ["3. nb_snapshot_before", "the Gold fact as it is, saved before any change"], kind="new", size=12.5)
    panel(s, 60, 370, 1120, 230, "4. fe_source_systems (for each SAP source system, both at a time)")
    s.arrow([(cx, 338), (cx, 418)])
    s.box(110, 420, 480, 150, ["4a. nb_transform_profitability (SYS_A)", "Silver CE1OC01 -> KPIs by SAP field code",
                               "-> margins -> replaces the SYS_A rows", "of gold.fact_profitability", "returns its warnings"],
          kind="new", size=12.5)
    s.box(650, 420, 480, 150, ["4a. nb_transform_profitability (SYS_B)", "Silver CE1OC02 -> KPIs by SAP field code",
                               "-> margins -> replaces the SYS_B rows", "of gold.fact_profitability", "returns its warnings"],
          kind="new", size=12.5)
    s.arrow([(cx, 600), (cx, 646)], label="when both SAP systems succeeded", label_at=(cx + 10, 626), label_anchor="start")
    s.box(sx, 648, sw, 100, ["5. nb_reconcile_after", "snapshot after; self-test: five planted", "faults must all be found; then before vs",
                             "after, column by column and row by row"], kind="new", size=12.5)
    s.box(820, 812, 340, 76, ["6. fail_reconcile", "the run ends red with the", "first failed check in the message"],
          kind="error", size=12)
    s.arrow([(sx + sw - 60, 748), (sx + sw - 60, 850), (818, 850)], label="failed", label_at=(sx + sw - 50, 800),
            label_anchor="start", color=RED)
    s.box(240, 812, 300, 76, ["Run succeeded", "self-test passed and 0 FAIL:", "the change is exactly the fix"], kind="ok", size=12)
    s.arrow([(sx + 60, 748), (sx + 60, 780), (390, 780), (390, 810)], label="succeeded", label_at=(400, 776), label_anchor="start")
    note(s, 30, 978, ["Numbers 1 to 6 are the execution order. Step 6 runs only when step 5 fails.",
                      "A missing SAP field does not stop step 4a: it is skipped, logged and returned as a warning; two columns for one field stop it."])
    s.save(str(OUT / "02_run.svg"), auto_legend=True)


# ------------------------------------------------------------------ 03 field lookup

def draw_field_lookup():
    s = Svg(WIDTH, 1060, "How one KPI field is found: by the SAP field code at the end of the Silver name")
    s.box(70, 70, 300, 76, ["Control row of meta.kpi_field", "material_costs, SYS_B, VV216, sign -1"], kind="new", size=12.5)
    s.arrow([(220, 146), (220, 186)])
    s.decision(220, 260, 330, 140, ["How many Silver columns", "end with _VV216?"])
    s.box(470, 90, 330, 76, ["0 columns: warning", "logged and returned; the field", "is not added, the others are"],
          kind="plain", size=12)
    s.box(470, 222, 330, 76, ["1 column: added", "coalesce(not_set_VV216, 0) x -1", "an empty value counts as 0"],
          kind="new", size=12)
    s.box(470, 354, 330, 76, ["2 or more: error", "the run stops: adding both", "would count the cost twice"],
          kind="error", size=12)
    s.arrow([(385, 260), (425, 260), (425, 128), (468, 128)], label="0", label_at=(444, 128))
    s.arrow([(425, 260), (468, 260)], label="1", label_at=(446, 260))
    s.arrow([(425, 260), (425, 392), (468, 392)], label="2+", label_at=(446, 392), color=RED)
    s.box(880, 222, 320, 76, ["Material costs (SYS_B)", "sum of sign x value over", "the 11 fields of the KPI"], kind="ok", size=12)
    s.arrow([(800, 260), (878, 260)])

    caption(s, 70, 490, "The rename, field by field (SYS_B, CE1OC02): what each version finds")
    before = {r["source_column"]: r["silver_column"] for r in read_csv("column_map_before_rename.csv") if r["sap_table"] == "CE1OC02"}
    after = {r["source_column"]: r["silver_column"] for r in read_csv("column_map_after_rename.csv") if r["sap_table"] == "CE1OC02"}
    fields = ["VV%d" % n for n in range(210, 222)] + ["VV270"]
    rows = [["SAP field", "Silver name before", "Silver name after", "Old: starts with material_costs_", "New: code in meta.kpi_field"]]
    for field in fields:
        if field <= "VV220":
            rows.append([field, before[field], after[field], "before: yes; after: no", "found and added"])
        else:
            rows.append([field, before[field], after[field], "no", "not a material field"])
    kinds = ["plain"] * len(fields)
    s.table(70, 504, [110, 230, 260, 260, 240], rows, size=12, row_kinds=kinds)
    note(s, 70, 1000, ["VV221 (trade goods) and VV270 (material overhead) are in the data but not in the KPI's control rows: never added.",
                      "Before the rename the old filter found VV210 ... VV220 by name; after it, none. The new lookup finds them under both names."])
    s.save(str(OUT / "03_field_lookup.svg"), auto_legend=True)


# ------------------------------------------------------------------ 04 data model

def draw_data_model():
    s = Svg(WIDTH, 870, "Data model: the control tables, the coverage view and the Gold fact")
    caption(s, 40, 70, "meta.load_table (01)")
    s.table(40, 82, [150, 220], [["Column", "Meaning"], ["load_group", "profitability"], ["source_system", "SYS_A, SYS_B"],
                                 ["sap_table", "CE1OC01, CE1OC02"], ["silver_table", "lh_silver.profitability.<table>"],
                                 ["is_active", "1 = in the run"]], size=12)
    caption(s, 450, 70, "meta.column_map (02)")
    s.table(450, 82, [150, 230], [["Column", "Meaning"], ["sap_table", "CE1OC02"], ["source_column", "SAP field: VV216"],
                                  ["silver_column", "<long name>_<field>"], ["", "e.g. not_set_VV216"]], size=12)
    caption(s, 870, 70, "meta.kpi_field (03)")
    s.table(870, 82, [130, 200], [["Column", "Meaning"], ["kpi_name", "material_costs, ..."], ["source_system", "SYS_A, SYS_B"],
                                  ["sap_table", "CE1OC02"], ["sap_field", "VV216 (a code)"], ["sign", "-1 cost, +1 credit"]], size=12)
    s.arrow([(640, 250), (640, 330)], dashed=True, label="name ends with _<sap_field>", label_at=(650, 300), label_anchor="start")
    s.arrow([(1035, 270), (1035, 360), (842, 360)], dashed=True)
    s.box(440, 332, 400, 84, ["meta.v_kpi_field_coverage (03)", "per KPI field: how many Silver columns", "1 = ok, 0 = warning, 2+ = the run stops"],
          kind="new", size=12)

    caption(s, 40, 470, "gold.fact_profitability (one row per CO-PA line item and currency type)")
    rows = [["Group", "Columns", "Where they come from"],
            ["Key", ["source_system, document_number_BELNR, item_POSNR,", "currency_type_PALEDGER"], "the run and Silver"],
            ["Time", "fiscal_year (from period_PERIO = YYYYPPP)", "computed"],
            ["Silver columns", ["every Silver column of both SAP systems, raw:", "components_VV210 (SYS_A), not_set_VV216 (SYS_B), ..."],
             "lh_silver, unchanged"],
            ["KPIs", ["ex_factory_sales, material_costs, raw_material_costs,", "production_costs, fixed_production_costs"],
             "sign x SAP fields from meta.kpi_field"],
            ["Margins", ["material_margin = sales + material", "net_contribution = material_margin + production",
                         "gross_margin = net_contribution + fixed production"], "sums of the KPIs (costs are negative)"]]
    s.table(40, 482, [150, 640, 370], rows, size=12)
    note(s, 40, 820, ["A column of the other SAP system is empty on a row: the union keeps every column of both SAP systems.",
                      "The checks find a field by its code and use the column that has a value on that row."])
    s.save(str(OUT / "04_data_model.svg"), auto_legend=True)


# ------------------------------------------------------------------ 05 folder map

def draw_folder_map():
    s = Svg(WIDTH, 620, "Folder map: every folder and file, and when it is used")
    rows = [["Folder / file", "What it holds", "Used"],
            ["fabric/nb_transform_profitability", ["the shared transformation: field lookup by SAP code,", "the three rules, KPIs, margins"], "step 4a of every run"],
            ["fabric/nb_reconcile_snapshots", ["snapshots, before vs after, planted-fault self-test;", "plain Python, also used on a laptop"], "steps 3 and 5"],
            ["fabric/pl_refresh_profitability", "the pipeline: six activities", "every run"],
            ["sql/01 to 03", ["control tables meta.load_table, meta.column_map, meta.kpi_field,", "seed rows and the coverage view"], "once, then a row per change"],
            ["sql/04_gold_checks.sql", ["totals, schema and row formulas on the SQL endpoint,", "for real volumes"], "before and after a fix"],
            ["data/ce1oc01_sys_a.csv, ce1oc02_sys_b.csv", "fake CO-PA line items of both SAP systems", "tests"],
            ["data/column_map_before / after_rename.csv", "the control rows before and after the regeneration", "tests"],
            ["data/kpi_field.csv, reconcile_rule.json", "the KPI control rows and the reconciliation rule", "tests, checks, pipeline"],
            ["data/snapshots/before, after", "the Gold fact before and after the fix", "checks, tests"],
            ["legacy/old_name_based.py", "the calculation before the fix, to reproduce the fault", "tests, make_snapshots"],
            ["checks/compare_snapshots.py", "the reconciliation from the command line", "by hand"],
            ["checks/make_snapshots.py", "builds data/snapshots on local Spark", "by hand"],
            ["tests/", "four pytest modules (see 06_tests)", "every change"]]
    s.table(40, 60, [360, 560, 240], rows, size=12)
    s.save(str(OUT / "05_folder_map.svg"))


# ------------------------------------------------------------------ 06 tests

def draw_tests():
    s = Svg(WIDTH, 470, "Tests: each module, what it proves and the data it uses")
    rows = [["Module", "What it proves", "Data", "Spark"],
            ["test_cpm_rename_old_vs_new", ["the old name-based version gives 0 on every SYS_B row after the rename,",
                                            "silently; the new one gives the same figures under both names;",
                                            "SYS_A identical in old and new; same columns; snapshots up to date"],
             ["both CO-PA files,", "both column maps"], "yes"],
            ["test_cpm_field_rules", ["empty = 0; missing field = warning, others still added; two columns =",
                                      "error; long name irrelevant; VV221 / VV270 never added; margins;",
                                      "a credit note"], "one-row frames", "yes"],
            ["test_cpm_reconcile", ["0 FAIL on the real snapshots; each of the five planted faults found",
                                    "by its own check; a blind check fails the self-test; open year",
                                    "reported only; command line exit codes"], "data/snapshots", "no"],
            ["test_cpm_control_rows", ["every Silver name ends with its SAP field; every KPI field has one",
                                       "column; the rename changed long names only; the 11 agreed fields;",
                                       "T-SQL seeds equal the CSV files"], ["column maps,", "kpi_field, sql/"], "no"]]
    s.table(40, 60, [230, 560, 250, 80], rows, size=12)
    note(s, 40, 410, ["Run: .venv\\Scripts\\python -m pytest projects/sap-profitability-cost-mapping/tests",
                      "Local Spark (local[1]) builds the fact with the real notebook code; the reconciliation runs as plain Python."])
    s.save(str(OUT / "06_tests.svg"))


# ------------------------------------------------------------------ 07 reconcile

def draw_reconcile():
    s = Svg(WIDTH, 1060, "The reconciliation: prove the check, then prove the change")
    s.db(60, 70, 260, 80, ["Snapshot before", "step 3, before the transform"], kind="changed", size=12.5)
    s.db(400, 70, 260, 80, ["Snapshot after", "step 5, after the transform"], kind="changed", size=12.5)
    s.box(230, 210, 260, 92, ["1. Self-test", "plants five faults in copies", "of 'after' and runs every", "check on each"],
          kind="new", size=12)
    s.arrow([(190, 150), (190, 180), (300, 180), (300, 208)])
    s.arrow([(530, 150), (530, 180), (420, 180), (420, 208)])
    s.decision(360, 380, 330, 120, ["Real snapshot clean and", "every planted fault found?"])
    s.arrow([(360, 302), (360, 318)])
    s.box(40, 470, 220, 76, ["Run ends red", "a check that misses a", "planted fault proves nothing"], kind="error", size=12)
    s.arrow([(195, 380), (150, 380), (150, 468)], label="no", label_at=(160, 410), label_anchor="start", color=RED)
    s.box(330, 470, 360, 210, ["2. Before vs after", "schema: same columns, types, order",
                               "rows: none lost, none added", "totals per SAP system, year, currency:",
                               "only the fixed KPI and its margins", "move, and the fixed KPI must move",
                               "row by row: the other SAP system identical;", "margins move by exactly the KPI change"],
          kind="new", size=12)
    s.arrow([(360, 440), (360, 452), (510, 452), (510, 468)], label="yes", label_at=(452, 452))
    s.box(330, 712, 360, 96, ["3. Formulas on every row after", "KPI = its SAP fields, never empty;",
                              "margins add up;", "raw material never above material"], kind="new", size=12)
    s.arrow([(510, 680), (510, 710)])
    s.box(330, 850, 170, 60, ["0 FAIL", "the run succeeds"], kind="ok", size=12)
    s.box(520, 850, 170, 60, ["1 FAIL or more", "the run ends red"], kind="error", size=12)
    s.arrow([(415, 808), (415, 848)])
    s.arrow([(605, 808), (605, 848)], color=RED)

    caption(s, 760, 80, "The five planted faults and the check that finds each")
    rows = [["Planted fault", "Found by"],
            [["not_deployed", "'after' = 'before'"], ["totals: the fixed KPI", "did not move"]],
            [["other_system_changed", "one SYS_A amount + 10"], ["rows: frozen column", "changed"]],
            [["cost_too_small", "one SAP field left out"], ["formulas: KPI is not", "its SAP fields"]],
            [["rows_lost", "one closed-year row gone"], ["rows: lost 1", ""]],
            [["column_dropped", "one column gone"], ["schema: column lost", ""]]]
    s.table(760, 94, [230, 200], rows, size=12)
    note(s, 760, 520, ["Rule file data/reconcile_rule.json:", "fixed_systems = SYS_B", "fixed_kpi = material_costs",
                       "margin_columns = the three margins", "open_year = reported, not compared",
                       "tolerances: 0.005 per row, 0.05 per total"])
    note(s, 40, 980, ["Same functions in Fabric (nb_reconcile_snapshots, steps 3 and 5) and on a laptop (checks/compare_snapshots.py).",
                      "At real volume the row checks run as SQL on the endpoint (sql/04_gold_checks.sql) and only the results come back."])
    s.save(str(OUT / "07_reconcile.svg"), auto_legend=True)


# ------------------------------------------------------------------ 08 margins

def draw_margins():
    with open(DATA / "snapshots" / "after" / "rows.csv", newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    row = [r for r in rows if r["document_number_BELNR"] == "0000500001" and r["currency_type_PALEDGER"] == "01"][0]
    s = Svg(WIDTH, 820, "One SYS_B row: from SAP value fields to the margins (document 0000500001, currency type 01)")
    fields = ["VV%d" % n for n in range(210, 222)] + ["VV270"]
    table = [["SAP field", "Silver column", "Value", "In material costs?"]]
    kinds = []
    for field in fields:
        name = [c for c in row if c.endswith("_" + field) and row[c] != ""]
        name = name[0] if name else [c for c in row if c.endswith("_" + field)][-1]
        value = row[name] or "(empty)"
        in_kpi = field <= "VV220"
        table.append([field, name, value, "yes, x -1" if in_kpi else "no"])
        kinds.append("plain")
    caption(s, 40, 70, "SAP value fields of the row (Silver names after the rename)")
    s.table(40, 82, [100, 250, 100, 150], table, size=12, row_kinds=kinds)
    x = 700
    caption(s, x, 70, "KPIs: sign x SAP fields from meta.kpi_field")
    caption(s, x, 408, "Margins: plain sums of the KPIs")
    s.box(x, 82, 500, 70, ["ex_factory_sales", "VV010 x +1 = %s" % row["ex_factory_sales"]], kind="new", size=12.5)
    s.box(x, 180, 500, 86, ["material_costs", "-(VV210 + VV211 + ... + VV220), empty = 0", "= %s" % row["material_costs"]],
          kind="new", size=12.5)
    s.box(x, 294, 500, 70, ["production_costs, fixed_production_costs", "VV300 x -1 = %s,  VV310 x -1 = %s" % (
        row["production_costs"], row["fixed_production_costs"])], kind="new", size=12.5)
    s.box(x, 424, 500, 70, ["material_margin = sales + material costs", "%s + (%s) = %s" % (
        row["ex_factory_sales"], row["material_costs"], row["material_margin"])], kind="ok", size=12.5)
    s.box(x, 520, 500, 70, ["net_contribution = material margin + production", "%s + (%s) = %s" % (
        row["material_margin"], row["production_costs"], row["net_contribution"])], kind="ok", size=12.5)
    s.box(x, 620, 500, 70, ["gross_margin = net contribution + fixed production", "%s + (%s) = %s" % (
        row["net_contribution"], row["fixed_production_costs"], row["gross_margin"])], kind="ok", size=12.5)
    s.arrow([(x + 250, 364), (x + 250, 422)])
    s.arrow([(x + 250, 494), (x + 250, 518)])
    s.arrow([(x + 250, 590), (x + 250, 618)])
    note(s, 40, 740, ["Before the fix the same row had material_costs = 0.00, so its material margin was the full ex-factory sales.",
                      "VV221 (trade goods) and VV270 (material overhead) sit in the row but are not material costs.",
                      "Fictitious amounts; the figures are read from data/snapshots/after when the diagram is drawn."])
    s.save(str(OUT / "08_margins.svg"), auto_legend=True)


if __name__ == "__main__":
    draw_at_a_glance()
    draw_architecture()
    draw_run()
    draw_field_lookup()
    draw_data_model()
    draw_folder_map()
    draw_tests()
    draw_reconcile()
    draw_margins()
    print("written to", OUT)
