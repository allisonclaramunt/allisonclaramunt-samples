"""Draw the diagrams of the PBIR front-end test project as SVG files.

    python projects/pbir-front-end-test/diagrams/source/diagrams.py
    python tools/diagrams/render_png.py projects/pbir-front-end-test/diagrams/*.svg

Writes, next to this folder:
    00_at_a_glance.svg   the whole pattern in one picture
    01_architecture.svg  what lives in git, what the tool reads, what a person still does
    02_run.svg           one run of front_end_test.py, step by step
    03_checks.svg        the six static checks: what each reads, its rule, the defect it catches
    04_data_model.svg    the example report (pages, buttons, bookmarks) and its model
    05_folder_map.svg    every folder and file, and when it is used
    06_tests.svg         each test module, what it proves and the fake data it uses
    07_level_keys.svg    saved matrix levels: matched by position, keyed to their own row field
    08_test_plan.svg     how the click-through plan is counted, slicer pairs included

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

def note(s, x, y, lines, size=12.5):
    """Plain explanation lines, left aligned."""
    s.text(x, y, lines, size=size, color="#37474f", anchor="start")


def text_width(text, size, bold):
    """Rough width of a text in pixels, a little generous on purpose."""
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
    """A table drawn as a box: its exact name (bold), what it is for, a rule, then one line per column."""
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
    for j, (column, what) in enumerate(columns):
        base = rule_y + 4 + size + j * line_h
        text_line(s, x + 12, base, column, size, 600, color)
        text_line(s, x + 12 + name_w, base, what, size, 400, color)
        warn_wide(column, name_w - 6, size, True, name)
        warn_wide(what, w - 24 - name_w, size, False, name)
    return (x, y, w, h)


FOLDER_COLUMNS = (16, 380, 900)  # x offsets inside a folder box: name, what it is, when it is used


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
    s = Svg(WIDTH, 470, "At a glance: test the report against its model before anyone clicks")
    card(s, 30, 70, 230, 92, ["rep_plant_output.Report", "PBIR folder in git: pages,", "visuals, buttons, bookmarks"])
    card(s, 30, 190, 230, 92, ["sm_plant_output.SemanticModel", "TMDL in git: tables, columns,", "measures, hierarchies"])
    card(s, 320, 110, 260, 132, ["checks/front_end_test.py", "1. reads both folders,", "files only, no Fabric call",
                                 "2. six static checks", "3. builds the test plan"], step=1)
    s.arrow([(260, 116), (318, 150)])
    s.arrow([(260, 236), (318, 204)])
    s.decision(705, 176, 170, 104, ["any finding?"])
    s.arrow([(580, 176), (618, 176)])
    card(s, 860, 64, 350, 92, ["Findings, exit code 1", "check, page, visual and what is wrong;",
                               "fixed in the files, then run again"], kind="error")
    s.arrow([(705, 124), (705, 110), (858, 110)], label="yes", label_at=(760, 104), color=RED)
    card(s, 860, 196, 350, 76, ["Clean, exit code 0", "the files are consistent with the model"], kind="ok")
    s.arrow([(790, 176), (820, 176), (820, 234), (858, 234)], label="no", label_at=(838, 205), label_anchor="start")

    card(s, 320, 320, 260, 92, ["test_plan.csv", "every tab, button, matrix level,", "slicer alone, pair, all together"],
         kind="ok", step=2)
    s.arrow([(450, 242), (450, 318)])
    card(s, 640, 320, 260, 92, ["A person", "clicks each case and fills", "the result column"], kind="actor", step=3)
    s.arrow([(580, 366), (638, 366)])
    card(s, 960, 320, 250, 92, ["Report editor", "the report live on the model,", "with real data"], kind="existing")
    s.arrow([(900, 366), (958, 366)])
    save_with_notes(s, "00_at_a_glance.svg", [
        "Numbers 1 to 3 are the order of work. The static checks read files only: no model refresh, no capacity.",
        "What files cannot prove (data behind a visual, an error when a row is opened live) goes into the test plan."],
        440)


# ------------------------------------------------------------------ 01 architecture

def draw_architecture():
    s = Svg(WIDTH, 640, "Architecture: what lives in git, what the tool reads, what a person still does")
    s.container(30, 55, 520, 470, "Git repository (Fabric git format)")
    list_card(s, 50, 90, 480, 210, "rep_plant_output.Report (PBIR)", [
        "- definition.pbir: byPath to the model folder",
        "- definition/pages/pages.json: the tabs, in order",
        "- pages/<page>/page.json: name, visibility",
        "- pages/<page>/visuals/<visual>/visual.json:",
        "  fields, sort, filters, saved matrix levels, links",
        "- definition/bookmarks/*.bookmark.json",
        "  and bookmarks.json"], kind="new")
    list_card(s, 50, 330, 480, 170, "sm_plant_output.SemanticModel (TMDL)", [
        "- definition/tables/<table>.tmdl:",
        "  columns, measures, hierarchies and their levels",
        "- relationships.tmdl, model.tmdl, database.tmdl",
        "- Direct Lake on the Gold lakehouse (placeholders)"], kind="new")
    s.arrow([(290, 300), (290, 328)], label="byPath", label_at=(298, 318), label_anchor="start")

    s.container(600, 55, 610, 300, "checks/ (standard library only, runs on a laptop or a build agent)")
    card(s, 620, 90, 270, 66, ["pbir_report.py", "pages, visuals, bookmarks,", "fields inside each visual"])
    card(s, 620, 172, 270, 66, ["tmdl_model.py", "tables, columns, measures,", "hierarchy level -> column"])
    card(s, 920, 110, 270, 110, ["front_end_test.py", "six static checks", "test plan and its CSV", "exit code 0 / 1 / 2"])
    s.arrow([(890, 123), (918, 140)])
    s.arrow([(890, 205), (918, 190)])
    s.arrow([(530, 190), (575, 190), (575, 123), (618, 123)])
    s.arrow([(530, 415), (590, 415), (590, 205), (618, 205)])
    card(s, 620, 285, 270, 56, ["Findings", "printed, one line each"], kind="error", size=12)
    card(s, 920, 285, 270, 56, ["test_plan.csv", "one row per click"], kind="ok", size=12)
    s.arrow([(1000, 220), (1000, 258), (755, 258), (755, 283)])
    s.arrow([(1110, 220), (1110, 283)])

    s.container(600, 385, 610, 140, "Report editor (outside this project)")
    card(s, 620, 425, 270, 80, ["A person", "works through test_plan.csv,", "writes each result"], kind="actor")
    card(s, 920, 425, 270, 80, ["The report live", "on the model with real data"], kind="existing")
    s.arrow([(1055, 341), (1055, 368), (755, 368), (755, 423)])
    s.arrow([(890, 465), (918, 465)])
    save_with_notes(s, "01_architecture.svg", [
        "The tool never calls Fabric or Power BI: it reads the same files a git-synced workspace stores.",
        "Green = in this project. The report editor and the live model are where the plan is clicked through."], 548)


# ------------------------------------------------------------------ 02 one run

def draw_run():
    s = Svg(WIDTH, 700, "One run of front_end_test.py, step by step")
    s.container(30, 55, 1180, 560, "python checks/front_end_test.py fabric/rep_plant_output.Report --plan test_plan.csv")
    card(s, 60, 95, 330, 76, ["Read definition.pbir", "datasetReference.byPath -> the model folder",
                              "(--model overrides it)"], step=1)
    s.decision(560, 133, 210, 90, ["model folder", "with tables?"])
    s.arrow([(390, 133), (453, 133)])
    card(s, 790, 98, 390, 70, ["Exit code 2", "\"MODEL not found\": nothing else runs"], kind="error")
    s.arrow([(665, 133), (788, 133)], label="no", label_at=(726, 127), color=RED)
    card(s, 60, 215, 330, 76, ["tmdl_model.read_model", "every tables/*.tmdl: columns, measures,",
                               "hierarchies and the column of each level"], step=2)
    s.arrow([(560, 178), (560, 196), (225, 196), (225, 213)], label="yes", label_at=(570, 192), label_anchor="start")
    card(s, 440, 215, 330, 76, ["pbir_report.read_report", "pages in tab order, visuals in tab order,",
                                "bookmarks and bookmarks.json"], step=3)
    s.arrow([(390, 253), (438, 253)])
    list_card(s, 820, 205, 360, 150, "Six static checks", [
        "- field: every field exists in the model",
        "- matrix: rows and values bound",
        "- level_key: saved levels keyed right",
        "- button: page and bookmark targets exist",
        "- bookmark: target page, list = files",
        "- tab: tabs = page folders, no empty tab"], kind="new")
    badge(s, 820, 205, 4)
    s.arrow([(770, 253), (818, 253)])
    card(s, 820, 395, 360, 70, ["Print the findings", "grouped by check: check, page / visual, message"], step=5)
    s.arrow([(1000, 355), (1000, 393)])
    card(s, 440, 395, 330, 70, ["Build the test plan", "tabs, buttons, matrix levels, slicers"], step=6)
    s.arrow([(818, 430), (772, 430)])
    card(s, 60, 395, 330, 70, ["Write test_plan.csv", "only with --plan; empty result column"], kind="ok", step=7)
    s.arrow([(438, 430), (392, 430)])
    s.decision(605, 545, 230, 90, ["any finding?"])
    s.arrow([(605, 465), (605, 498)])
    card(s, 60, 515, 330, 60, ["Exit code 0", "the plan is ready to click"], kind="ok")
    s.arrow([(490, 545), (392, 545)], label="no", label_at=(440, 539))
    card(s, 850, 515, 330, 60, ["Exit code 1", "a build step that runs it fails"], kind="error")
    s.arrow([(720, 545), (848, 545)], label="yes", label_at=(784, 539), color=RED)
    save_with_notes(s, "02_run.svg", [
        "Numbers 1 to 7 are the execution order. Dashed frame = one run of the command.",
        "The plan is built even when there are findings, so the person who fixes the files sees the size of the click-through."],
        640)


# ------------------------------------------------------------------ 03 checks

def draw_checks():
    s = Svg(WIDTH, 760, "The six static checks: what each reads, its rule and the defect planted for it")
    for x, title in ((30, "Check"), (230, "Reads"), (560, "Rule"), (900, "Planted in the defects copy")):
        text_line(s, x, 72, title, 13, 700, "#455a64")
    rows = [
        ("field", ["every field reference", "in visual.json: projections,", "sorts, filters, saved levels"],
         ["the table holds it as a column,", "a measure or a hierarchy level"],
         ["measure Scrap Rate % (renamed in", "the model); filter on a dropped column"]),
        ("matrix", ["queryState of every", "pivotTable visual"],
         ["Rows and Values both bound"],
         ["matrix_output_by_work_centre:", "values removed, rows left"]),
        ("level_key", ["expansionStates of every", "matrix, and the row fields"],
         ["saved level i is keyed to the row", "field at position i (see 07)"],
         ["a level keyed to another column;", "a level with no identity key"]),
        ("button", ["visualLink of every", "action button"],
         ["a page button opens a page", "that exists; a bookmark button", "applies a bookmark that exists"],
         ["a home button to a removed page;", "a button to a deleted bookmark"]),
        ("bookmark", ["*.bookmark.json and", "bookmarks.json"],
         ["the bookmark opens a page", "that exists; list = files"],
         ["bm_scrap_pl01 opens a page", "that was renamed"]),
        ("tab", ["pages.json pageOrder,", "page folders, page.json"],
         ["every tab has a folder, every folder", "a tab; a visible tab has visuals"],
         ["page_1: an empty page", "left in the tabs"]),
    ]
    y = 88
    for check, reads, rule, planted in rows:
        h = max(len(reads), len(rule), len(planted)) * 17 + 26
        card(s, 30, y, 170, h, [check], size=13)
        card(s, 230, y, 300, h, reads, kind="existing")
        card(s, 560, y, 310, h, rule, kind="new")
        card(s, 900, y, 310, h, planted, kind="error")
        s.arrow([(200, y + h / 2), (228, y + h / 2)])
        s.arrow([(530, y + h / 2), (558, y + h / 2)])
        s.arrow([(870, y + h / 2), (898, y + h / 2)], color=RED)
        y += h + 16
    save_with_notes(s, "03_checks.svg", [
        "Every row: the check reads the grey part of the files, applies the green rule, and finds the red defect planted for it.",
        "The defects copy holds 9 defects; the clean report holds none. The first line of each card is bold for reading only."],
        y + 10)


# ------------------------------------------------------------------ 04 data model

def draw_data_model():
    s = Svg(WIDTH, 640, "Data model: the example report, where its buttons go, and the model it reads")
    s.container(30, 55, 620, 540, "rep_plant_output.Report: 4 tabs, 2 bookmarks")
    card(s, 50, 95, 580, 70, ["home", "txt_title; 3 page buttons; btn_scrap_pl01 (bookmark button)"], kind="new")
    card(s, 50, 230, 180, 140, ["output_overview", "3 slicers: plant, year,", "work centre group;",
                                "card, column chart,", "matrix by work centre"], kind="new")
    card(s, 245, 230, 180, 140, ["scrap_analysis", "2 slicers: plant,", "product group;",
                                 "matrix by material,", "table with a filter"], kind="new")
    card(s, 440, 230, 190, 140, ["plan_vs_actual", "4 slicers: plant, year,", "work centre, material;",
                                 "matrix: Year > Month >", "Week > work centre;", "btn_current_year"], kind="new")
    for cx in (140, 335, 535):
        s.arrow([(cx, 165), (cx, 228)])
    card(s, 245, 450, 180, 90, ["bm_scrap_pl01", "opens scrap_analysis,", "applied from home"], kind="new")
    card(s, 440, 450, 190, 90, ["bm_plan_current_year", "opens plan_vs_actual,", "applied on that page"], kind="new")
    s.arrow([(335, 450), (335, 372)], dashed=True)
    s.arrow([(535, 450), (535, 372)], dashed=True)

    s.container(680, 55, 530, 540, "sm_plant_output.SemanticModel")
    entity(s, 700, 90, 490, "fact_production", ["day x plant x work centre x material x order"], [
        ("6 measures", "Confirmed / Scrap / Planned Quantity,"),
        ("", "Scrap %, Yield %, Plan Attainment %"),
        ("order_number", "the only visible column; the rest are keys"),
        ("", "and quantities behind the measures")], name_w=120)
    entity(s, 700, 250, 490, "dim_date", ["one row per day"], [
        ("columns", "date, year, month_name, iso_week, year_month"),
        ("Calendar", "hierarchy: Year (year), Month (month_name),"),
        ("", "Week (iso_week)")], name_w=120)
    entity(s, 700, 390, 235, "dim_plant", ["plant (T001W.WERKS)"], [("plant_name", "")], name_w=110)
    entity(s, 955, 390, 235, "dim_material", ["material (MARA.MATNR)"],
           [("material_name", ""), ("product_group", "")], name_w=110)
    entity(s, 700, 497, 490, "dim_work_centre", ["work centre (CRHD.ARBPL)"],
           [("work_centre_name", "work_centre_group")], name_w=140)
    save_with_notes(s, "04_data_model.svg", [
        "Solid arrows = page buttons on home; dashed = each bookmark to the page it opens. Every page also has a Home button (not drawn).",
        "The model: one fact and four dimensions on the Gold lakehouse; the report binds to it by relative path."], 620)


# ------------------------------------------------------------------ 05 folder map

def draw_folder_map():
    s = Svg(WIDTH, 760, "Folder map: every folder and file, and when it is used")
    y = 70
    for offset, title in zip(FOLDER_COLUMNS, ("Folder / file", "What it is", "When it is used")):
        text_line(s, 30 + offset, y, title, 12.5, 700, "#455a64")
    groups = [
        ("fabric/", "the report and its model, in Fabric git format", [
            ("rep_plant_output.Report/", "the clean PBIR report: 4 tabs, 24 visuals, 2 bookmarks", "input of every run"),
            ("sm_plant_output.SemanticModel/", "TMDL: 1 fact, 4 dimensions, 6 measures, 1 hierarchy",
             "found through definition.pbir"),
        ]),
        ("checks/", "the front-end test, standard library only", [
            ("front_end_test.py", "the six checks, the test plan, its CSV, the command line", "every run"),
            ("pbir_report.py", "reads pages, visuals, bookmarks and the fields of a visual", "steps 1 and 3"),
            ("tmdl_model.py", "reads tables, columns, measures and hierarchy levels", "step 2"),
        ]),
        ("tests/", "pytest, pure Python (see 06_tests)", [
            ("conftest.py", "loads the modules; the clean report, the defects copy, a writable copy", "pytest"),
            ("test_fe_*.py (5 modules)", "model reader, report reader, checks, test plan, command line", "pytest"),
            ("fixtures/rep_plant_output_defects.Report/", "the clean report with 9 planted defects", "pytest"),
        ]),
    ]
    y += 12
    for folder, purpose, rows in groups:
        y += folder_box(s, 30, y, 1180, folder, purpose, rows) + 12
    y += folder_box(s, 30, y, 1180, "documentation", "read by people, never by a run", [
        ("README.md", "this project explained, diagram by diagram", "-"),
        ("diagram.md", "one run as a Mermaid chart", "-"),
        ("diagrams/", "these pictures; source/diagrams.py draws them", "-"),
    ], kind="plain") + 12
    save_with_notes(s, "05_folder_map.svg", [
        "Step numbers = the execution order of 02_run. White = documentation, never used by a run.",
        "Folders under tests/fixtures are skipped by the repository's Fabric item validator: the defects copy is broken on purpose."],
        y + 6)


# ------------------------------------------------------------------ 06 tests

def draw_tests():
    s = Svg(WIDTH, 1000, "Tests: each module, what it proves and the fake data it uses")
    for x, title in ((30, "Fake data it uses"), (400, "Test module"), (690, "What it proves")):
        text_line(s, x, 72, title, 13, 700, "#455a64")
    rows = [
        ("sm_plant_output (TMDL)", ["- the 5 table files", "- one inline table file", "  with quoted names"],
         ["test_fe_model_reader.py", "tmdl_model.py"],
         "The model is read right",
         ["- 5 tables; columns and measures kept apart",
          "- Calendar: Year -> year, Month -> month_name, Week -> iso_week",
          "- a level's column line is not a table column",
          "- 'Scrap %' and 'Plant''s name' lose their quotes"]),
        ("rep_plant_output (PBIR)", ["- the clean report", "- the defects copy", "- an alias-only reference"],
         ["test_fe_report_reader.py", "pbir_report.py"],
         "The report is read right",
         ["- tabs in pageOrder; visuals per page 5 / 7 / 5 / 7",
          "- the model found through byPath, from both reports",
          "- page and bookmark button links; a text box has none",
          "- fields from projections, filters and saved levels",
          "- a reference through a query alias is not a model field"]),
        ("defects copy + writable copy", ["- 9 planted defects", "- a copy of the clean report", "  changed by one test each"],
         ["test_fe_checks.py", "front_end_test.py"],
         "Each check finds its defect, and only it",
         ["- clean report: no findings",
          "- defects copy: exactly the 9 (check, page, visual) planted",
          "- messages name the kind, the field and the target",
          "- a row added on top shifts the saved level: found",
          "- more saved levels than rows; no saved state passes",
          "- bookmarks.json vs files; tabs vs folders; hidden empty page OK"]),
        ("clean report", ["- 3 slicer pages: 3, 2, 4", "- 3 matrices, 8 buttons"],
         ["test_fe_test_plan.py", "front_end_test.py"],
         "The test plan is complete",
         ["- 4 tabs, 8 buttons, 5 matrix levels",
          "- per page: n alone, n several, n(n-1)/2 pairs,",
          "  all together when n >= 3: 9 + 9 + 10 + 2",
          "- 20 distinct fields; CSV with 47 rows and a result column"]),
        ("both reports", ["- an empty folder", "  as a missing model"],
         ["test_fe_cli.py", "front_end_test.py"],
         "The command line",
         ["- clean: exit 0, \"Findings: 0\", total 47",
          "- defects: exit 1, every finding names page and visual",
          "- no model: exit 2; --model and --plan work"]),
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
    card(s, 30, y + 4, 1180, 56, [
        "Run from the repository root (Python 3.8 venv; pytest only, no Spark)",
        r".venv\Scripts\python -m pytest projects/pbir-front-end-test/tests"], kind="plain", size=12.5)
    save_with_notes(s, "06_tests.svg", [
        "Arrows: the fake data feeds the module; the module proves the results on the right. "
        "Nothing is opened in a report editor by the tests."], y + 84)


# ------------------------------------------------------------------ 07 level keys

def level_row(s, y, title, kind, cells, verdict, verdict_kind):
    """One example: the row fields of a matrix, the saved levels under them, and the verdict."""
    text_line(s, 30, y + 18, title, 13, 700, "#37474f")
    x = 30
    for row_field, key, cell_kind in cells:
        card(s, x, y + 32, 190, 44, ["row " + row_field], kind="existing", size=12)
        card(s, x, y + 94, 190, 52, key, kind=cell_kind, size=12)
        s.arrow([(x + 95, y + 76), (x + 95, y + 92)])
        x += 210
    card(s, 880, y + 50, 330, 80, verdict, kind=verdict_kind)


def draw_level_keys():
    s = Svg(WIDTH, 760, "Saved matrix levels: matched by position, keyed to their own row field")
    note(s, 30, 62, ["A matrix saves which rows were opened (expansionStates). Each saved level carries an identity key.",
                     "The editor matches saved levels to row fields by position: level 1 to row 1, level 2 to row 2."],
         size=12.5)
    level_row(s, 95, "Keyed right: opening a row works", "new", [
        ("1: product_group", ["level 1 keyed to", "product_group"], "new"),
        ("2: material_name", ["(not saved)"], "plain")],
        ["Passes", "level 1 key = row 1 field"], "ok")
    level_row(s, 260, "No identity key: 'Error fetching data' when a row is opened", "new", [
        ("1: Calendar.Year", ["level 1 keyed to", "year"], "new"),
        ("2: Calendar.Month", ["level 2 keyed to", "month_name"], "new"),
        ("3: Calendar.Week", ["level 3:", "no identity key"], "error")],
        ["level_key finding", "saved level 3 has no identity key"], "error")
    level_row(s, 425, "Keyed to another column", "new", [
        ("1: product_group", ["level 1 keyed to", "material"], "error"),
        ("2: material_name", ["(not saved)"], "plain")],
        ["level_key finding", "keyed to dim_material[material],", "expected [product_group]"], "error")
    level_row(s, 590, "A row added on top: every saved level shifts by one", "new", [
        ("1: plant_name (new)", ["level 1 keyed to", "product_group"], "error"),
        ("2: product_group", ["(was level 1)"], "plain"),
        ("3: material_name", ["(not saved)"], "plain")],
        ["level_key finding", "level 1 keyed to product_group,", "expected plant_name"], "error")
    save_with_notes(s, "07_level_keys.svg", [
        "Grey = the matrix's row fields in order; under each, the saved level at the same position. "
        "Hierarchy levels are keyed to the column behind the level in the model.",
        "An old name in a level's queryRefs is not checked: the position and the key decide, as in the editor."], 755)


# ------------------------------------------------------------------ 08 test plan

def draw_test_plan():
    s = Svg(WIDTH, 640, "The test plan: what a person clicks, and how each kind is counted")
    rows = [
        ["Kind of case", "Rule", "output_overview", "scrap_analysis", "plan_vs_actual", "home", "Total"],
        ["tab", "every visible tab in pages.json", "1", "1", "1", "1", "4"],
        ["button", "every page or bookmark button", "1", "1", "2", "4", "8"],
        ["matrix_level", "one row opened per level below the top", "1", "1", "3", "-", "5"],
        ["slicer_alone", "n: each slicer with one value", "3", "2", "4", "-", "9"],
        ["slicer_several", "n: each slicer with several values", "3", "2", "4", "-", "9"],
        ["slicer_pair", "n(n-1)/2: every pair on the page", "3", "1", "6", "-", "10"],
        ["slicers_all", "1 when n >= 3 (with 2, all = the pair)", "1", "0", "1", "-", "2"],
        ["total", "", "13", "8", "21", "5", "47"],
    ]
    kinds = ["plain"] * 7 + ["ok"]
    s.table(30, 60, [150, 330, 150, 140, 140, 90, 90], rows, size=12.5, row_kinds=kinds)
    text_line(s, 30, 425, "output_overview: 3 slicers give 3 x 2 / 2 = 3 pairs and one all-together case", 13, 700, "#37474f")
    names = ["slc_plant", "slc_year", "slc_work_centre_group"]
    for i, name in enumerate(names):
        card(s, 30 + i * 230, 440, 200, 44, [name], kind="existing", size=12)
    pairs = ["slc_plant + slc_year", "slc_plant + slc_work_centre_group", "slc_year + slc_work_centre_group"]
    for i, pair in enumerate(pairs):
        card(s, 30 + i * 230, 510, 210 if i else 200, 44, [pair], kind="ok", size=11.5)
    card(s, 30, 575, 670, 40, ["all together: slc_plant + slc_year + slc_work_centre_group"], kind="ok", size=12)
    list_card(s, 760, 430, 450, 185, "Why each kind is there", [
        "- a slicer alone can work while a pair blanks a visual",
        "- several values test that totals add up",
        "- a level opened with + fails where 'expand all' works",
        "- a button can point to a page that is gone",
        "- the result column turns the plan into evidence"], kind="new")
    save_with_notes(s, "08_test_plan.svg", [
        "Counts of the clean example report, as test_fe_test_plan.py asserts them; the CSV has one row per case, "
        "in the order of the table."], 640)


def main():
    draw_at_a_glance()
    draw_architecture()
    draw_run()
    draw_checks()
    draw_data_model()
    draw_folder_map()
    draw_tests()
    draw_level_keys()
    draw_test_plan()


if __name__ == "__main__":
    main()
