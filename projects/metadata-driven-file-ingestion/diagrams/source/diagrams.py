"""Diagrams of the metadata-driven file ingestion project, drawn with tools/diagrams/svgkit.py.

    python projects/metadata-driven-file-ingestion/diagrams/source/diagrams.py

Writes 00_at_a_glance.svg, 01_architecture.svg, 02_pipeline_run.svg, 03_reload_modes.svg, 04_data_model.svg,
05_folder_map.svg, 06_tests.svg, 07_file_pick.svg and 08_read_as_text.svg next to this folder.
Rules and checklist: tools/diagrams/README.md.
"""
import sys
from pathlib import Path

# source -> diagrams -> metadata-driven-file-ingestion -> samples -> repository root
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools" / "diagrams"))
from svgkit import Svg  # noqa: E402

OUT = Path(__file__).resolve().parents[1]
FAIL_COLOR = "#c62828"
LINE_COLOR = "#455a64"


# ---------------------------------------------------------------- small helpers

def text_width(line, size, bold=False):
    """Rough width of a line in Segoe UI, to warn before a text leaves its box.

    Example: text_width("nb_load_file", 12.5, bold=True) -> about 87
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


def red_arrow(s, points, label=None, label_at=None):
    """A solid red arrow (a failure branch of a decision), with a red head."""
    fail_arrow(s, points)
    s.parts[-1] = s.parts[-1].replace(' stroke-dasharray="5 4"', "")
    if label:
        s.text(label_at[0], label_at[1] - 6, [label], size=11.5, color=FAIL_COLOR)


def side_label(s, x, y, text, color=LINE_COLOR):
    """A label next to a vertical arrow, left-aligned at x."""
    s.text(x, y, [text], size=11.5, color=color, anchor="start")


def numbers_line(s, y, text):
    """The legend line that says the numbers are the execution order."""
    badge(s, 42, y - 4, "1")
    s.text(60, y, [text], size=12, anchor="start", color="#37474f")


# ---------------------------------------------------------------- 01 architecture

def draw_architecture():
    s = Svg(1240, 680, "Metadata-driven file ingestion: control tables, pipeline, loader and Bronze")

    # Control tables
    s.container(30, 60, 360, 545, "sqldb_meta (control tables)")
    box(s, 50, 95, 320, 88, ["meta.file_registry", "one row per file: file-name pattern, folder,",
                             "sheet, header row, target table,", "load mode, source-tag rule, active flag"])
    box(s, 100, 212, 270, 52, ["meta.load_group_file", "which files belong to which load group"])
    box(s, 50, 296, 320, 70, ["meta.v_file_orchestration", "the active files of one load group",
                              "(link active and file active)"])
    box(s, 50, 490, 320, 92, ["meta.run_log", "records one row per failed file:",
                              "run id, load group, file, folder,", "error message and time"], kind="changed")
    s.arrow([(70, 183), (70, 294)])
    s.arrow([(235, 264), (235, 294)])

    # Schedule and the pipeline run
    box(s, 490, 60, 320, 52, ["Pipeline schedule", "one per load group: planning, sales"], kind="existing")
    s.container(470, 135, 360, 330, "pl_load_files run")
    box(s, 490, 168, 320, 110, ["pl_load_files", "Lookup: the active files of the group",
                                "ForEach: nb_load_file per file, 10 at a time",
                                "a failed file is logged, the others go on",
                                "end: the run fails if any file failed"])
    box(s, 490, 338, 320, 110, ["nb_load_file", "finds the newest file matching the pattern,",
                                "reads every value as text, adds",
                                "_source_file, _source_tag, _loaded_at,",
                                "writes REPLACE or FULL, returns JSON"])
    s.db(490, 510, 320, 84, ["lh_bronze Delta tables", "one raw table per registered file",
                             "(file_budget, file_price_list, ...)"], kind="ok")

    # 1 schedule -> pipeline
    s.arrow([(650, 112), (650, 166)])
    badge(s, 650, 150, "1")
    side_label(s, 668, 129, "passes load_group")
    # 2 view -> pipeline (Lookup)
    s.arrow([(370, 331), (420, 331), (420, 200), (488, 200)])
    badge(s, 420, 265, "2")
    # 3 pipeline -> notebook
    s.arrow([(650, 278), (650, 336)])
    badge(s, 650, 307, "3")
    side_label(s, 668, 311, "one control row per file")
    # 4 Excel file -> notebook
    box(s, 890, 349, 320, 88, ["Excel files", "business workbooks in the lh_bronze Files",
                               "area: Files/business_files/<folder_path>"], kind="existing")
    s.arrow([(890, 393), (812, 393)])
    badge(s, 860, 393, "4")
    # 5 notebook -> Bronze
    s.arrow([(650, 448), (650, 508)])
    badge(s, 650, 486, "5")
    side_label(s, 668, 490, "REPLACE or FULL")
    # 6 failed file -> run log (written by the pipeline's stored-procedure step)
    fail_arrow(s, [(490, 255), (455, 255), (455, 536), (372, 536)])
    badge(s, 455, 400, "6", failure=True)

    # Notes on the right
    box(s, 890, 60, 320, 70, ["Adding a file: two control rows", "one in meta.file_registry, one in",
                              "meta.load_group_file; no code change"], kind="plain")
    box(s, 890, 512, 320, 70, ["Silver / Gold (not in this project)", "typing, unpivot, business rules"],
        kind="plain")
    s.arrow([(810, 552), (888, 552)], dashed=True)

    numbers_line(s, 650, "Numbers = execution order. Step 6 runs only for a file that failed: "
                         "the pipeline writes its meta.run_log row and the other files go on.")
    s.save(OUT / "01_architecture.svg", auto_legend=True)


# ---------------------------------------------------------------- 02 pipeline run

def draw_pipeline_run():
    s = Svg(1240, 740, "pl_load_files: one run for one load group")

    s.container(265, 60, 745, 620, "pl_load_files (parameter load_group)")

    # 1 Lookup
    box(s, 25, 100, 220, 60, ["meta.v_file_orchestration", "active files per load group"])
    box(s, 420, 95, 400, 70, ["Lookup files of load group", "reads meta.v_file_orchestration for the group",
                              "one row per file; 2 retries"])
    badge(s, 420, 95, "1")
    s.arrow([(245, 130), (418, 130)], label="rows of the group", label_at=(332, 130))

    # 2 ForEach, 3 Load file
    s.container(290, 200, 670, 345, "For each file, 10 at a time", title_x=316)
    badge(s, 290, 200, "2")
    s.arrow([(620, 165), (620, 233)])
    box(s, 420, 235, 400, 70, ["Load file", "runs nb_load_file with the file's control row",
                               "no retry; 1 hour timeout"])
    badge(s, 420, 235, "3")
    s.db(1025, 222, 190, 80, ["lh_bronze", "one raw Delta table", "per registered file"], kind="ok")
    s.arrow([(820, 262), (1023, 262)], label="REPLACE or FULL", label_at=(895, 262))

    # Did the file fail?
    s.arrow([(620, 305), (620, 333)])
    s.decision(620, 375, 220, 80, ["Load file failed?"])
    s.arrow([(730, 375), (788, 375)], label="no", label_at=(759, 375))
    box(s, 790, 350, 150, 50, ["File loaded", "iteration ends"], kind="ok")

    # 4a / 4b on failure
    red_arrow(s, [(620, 415), (620, 437), (470, 437), (470, 453)])
    red_arrow(s, [(620, 437), (770, 437), (770, 453)])
    side_label(s, 630, 430, "yes", color=FAIL_COLOR)
    box(s, 330, 455, 280, 70, ["Log file failure", "meta.usp_log_file_failure writes",
                               "one meta.run_log row; 2 retries"], kind="error")
    badge(s, 330, 455, "4a", failure=True)
    box(s, 630, 455, 280, 70, ["Remember failed file", "adds the file to the",
                               "failed_files list"], kind="error")
    badge(s, 630, 455, "4b", failure=True)
    box(s, 20, 455, 225, 70, ["meta.run_log", "per failed file: run id, group,",
                              "file, folder, error message"], kind="changed")
    fail_arrow(s, [(330, 490), (247, 490)])

    # 5 Any file failed, 6 Fail
    s.arrow([(620, 545), (620, 571)])
    side_label(s, 632, 563, "every file had its turn")
    s.decision(620, 615, 260, 84, ["Any file failed", "failed_files not empty?"])
    badge(s, 530, 590, "5")
    red_arrow(s, [(750, 615), (788, 615)], label="yes", label_at=(769, 615))
    box(s, 790, 580, 210, 70, ["Fail run with file list", "names each failed file;",
                               "details in meta.run_log"], kind="error")
    badge(s, 790, 580, "6", failure=True)
    s.arrow([(490, 615), (452, 615)], label="no", label_at=(471, 615))
    box(s, 300, 585, 150, 60, ["Run succeeded", "every file loaded"], kind="ok")

    numbers_line(s, 712, "Numbers = execution order. 3 runs once per file, 10 files at a time; "
                         "4a and 4b run together, only for a file that failed; 5 waits for every file.")
    s.save(OUT / "02_pipeline_run.svg", auto_legend=True)


# ---------------------------------------------------------------- 03 reload modes

REPLACE_COLS = [100, 50, 190]
FULL_COLS = [150, 50, 140]


def caption(s, x, y, text):
    s.text(x, y, [text], size=12.5, anchor="start", color="#263238", bold_first=True)


def note(s, x, y, text):
    s.text(x, y, [text], size=12, anchor="start", color="#37474f")


def draw_reload_modes():
    s = Svg(1240, 770, "REPLACE and FULL: a reload never duplicates rows")

    # REPLACE
    s.text(30, 75, ["REPLACE: each file owns the rows of its source tag"], size=15, anchor="start",
           bold_first=True)
    caption(s, 30, 112, "file_sales_targets before the run")
    s.table(30, 122, REPLACE_COLS, [["_source_tag", "rows", "in this run"],
                                     ["2025", "3", "deleted: tag of the file"],
                                     ["2026", "2", "not touched"]], row_kinds=["changed", "plain"])
    box(s, 450, 95, 360, 52, ["Sales_Targets_2025.xlsx", "corrected file, 2 rows; source tag 2025"],
        kind="existing")
    s.container(430, 165, 400, 181, "nb_load_file, load_mode REPLACE")
    box(s, 450, 208, 360, 50, ["Delete the rows of tag 2025", "_source_tag = '2025': 3 rows go"])
    badge(s, 450, 208, "1")
    box(s, 450, 282, 360, 50, ["Append the file's rows", "2 rows tagged 2025; new columns merge in"])
    badge(s, 450, 282, "2")
    s.arrow([(760, 147), (760, 206)])
    s.arrow([(630, 258), (630, 280)])
    s.arrow([(370, 171), (410, 171), (410, 233), (448, 233)])
    caption(s, 870, 248, "file_sales_targets after the run")
    s.table(870, 258, REPLACE_COLS, [["_source_tag", "rows", "in this run"],
                                      ["2025", "2", "appended from the file"],
                                      ["2026", "2", "not touched"]], row_kinds=["ok", "plain"])
    s.arrow([(810, 307), (868, 307)])
    note(s, 870, 377, "Same file again: still 2 rows of 2025, never 4.")

    # FULL
    s.text(30, 395, ["FULL: the newest file is the whole table"], size=15, anchor="start", bold_first=True)
    caption(s, 30, 432, "file_price_list before the run")
    s.table(30, 442, FULL_COLS, [["_source_tag", "rows", "in this run"],
                                  ["Price_List_2026-10", "3", "overwritten"]], row_kinds=["changed"])
    box(s, 450, 415, 360, 52, ["Price_List_2026-11.xlsx", "newest match, 2 rows; tag Price_List_2026-11"],
        kind="existing")
    s.container(430, 485, 400, 105, "nb_load_file, load_mode FULL")
    box(s, 450, 528, 360, 50, ["Overwrite the table", "rows and schema: the file's 2 rows only"])
    badge(s, 450, 528, "1")
    s.arrow([(760, 467), (760, 526)])
    s.arrow([(370, 491), (410, 491), (410, 553), (448, 553)])
    caption(s, 870, 494, "file_price_list after the run")
    s.table(870, 504, FULL_COLS, [["_source_tag", "rows", "in this run"],
                                   ["Price_List_2026-11", "2", "the file's rows only"]], row_kinds=["ok"])
    s.arrow([(810, 553), (868, 553)])
    note(s, 870, 591, "Same file again: the same 2 rows.")

    # Why
    box(s, 30, 625, 1180, 92, [
        "Why a reload never duplicates rows",
        "REPLACE deletes the rows of the file's own source tag before it appends; FULL overwrites the whole table.",
        "Any other load_mode fails before a file is read, so nothing is written.",
        "Delete and append are two Delta commits: a reader in between sees the tag missing; "
        "running the load again fixes a failed append."], kind="plain")

    numbers_line(s, 748, "Numbers = execution order inside nb_load_file.")
    s.save(OUT / "03_reload_modes.svg", auto_legend=True)


# ---------------------------------------------------------------- helpers for tables and entities

TABLE_SIZE = 11.5
TABLE_PAD = 5


def check_table(col_widths, rows, size=TABLE_SIZE, pad=TABLE_PAD, name=""):
    """Warn when a cell text is wider than its column (checklist point 1)."""
    for row in rows:
        for column, (cell, width) in enumerate(zip(row, col_widths)):
            for i, line in enumerate(cell if isinstance(cell, list) else [cell]):
                bold = column == 0 and i == 0
                if text_width(line, size, bold=bold) > width - 2 * pad - 2:
                    print("WARNING: '{}' is about {:.0f}px in a {}px column ({})".format(
                        line, text_width(line, size, bold=bold), width, name))


def table(s, x, y, col_widths, rows, header=True, row_kinds=None, size=12, pad=7):
    """A checked table; returns its height."""
    check_table(col_widths, rows, size, pad, rows[0][0] if rows else "")
    return s.table(x, y, col_widths, rows, size=size, pad=pad, header=header, row_kinds=row_kinds)


def entity(s, x, y, col_widths, lines, rows, kind="new"):
    """A table or view: a coloured head (exact name + purpose), then one row per column.

    Example: entity(s, 30, 60, [140, 230], ["meta.run_log", "one row per failed file"], [["file_id", "the file"]])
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
    s = Svg(1240, 495, "Metadata-driven file ingestion at a glance")

    box(s, 590, 50, 260, 65, ["Business Excel files", "budget, forecast, targets, prices"], kind="existing")
    box(s, 30, 218, 250, 88, ["meta.file_registry", "one control row per file:", "pattern, sheet, target, mode"])
    s.container(330, 160, 520, 195, "pl_load_files run (one load group)")
    box(s, 350, 190, 220, 145, ["pl_load_files", "reads the control rows", "of one load group,",
                                "runs the loader for", "each file, 10 at a time"])
    box(s, 610, 190, 220, 145, ["nb_load_file", "newest matching file,", "every value as text,",
                                "lineage columns,", "REPLACE or FULL"])
    s.db(900, 207, 310, 110, ["lh_bronze Delta tables", "one raw table per file,", "ready for Silver / Gold"],
         kind="ok")

    s.arrow([(280, 262), (348, 262)])
    badge(s, 314, 262, "1")
    s.arrow([(570, 262), (608, 262)])
    badge(s, 589, 262, "2")
    s.arrow([(720, 115), (720, 188)])
    side_label(s, 730, 142, "reads the newest match")
    s.arrow([(830, 262), (898, 262)])
    badge(s, 864, 262, "3")

    promises = [
        ["A new file is a row, not code", "one row in meta.file_registry and", "one in meta.load_group_file"],
        ["One bad file fails alone", "it gets a meta.run_log row; the others", "load; the run fails at the end"],
        ["A reload never doubles rows", "REPLACE swaps the file's own rows;", "FULL overwrites the table"],
    ]
    for position, lines in enumerate(promises):
        box(s, 30 + position * 400, 380, 380, 72, lines, kind="plain")

    numbers_line(s, 482, "Numbers = execution order: 1 read the control rows of the group, "
                         "2 load each file, 3 write its Bronze table.")
    s.save(OUT / "00_at_a_glance.svg", auto_legend=True)


# ---------------------------------------------------------------- 04 data model

REGISTRY_ROWS = [
    ["file_id", "primary key; explicit ID, no identity"],
    ["file_key", "short readable name, unique (budget)"],
    ["folder_path", "folder under the files root"],
    ["file_name_pattern", ["regex on the file name,", r"e.g. ^FY\d{4}_Budget\.xlsx$"]],
    ["sheet_name", "worksheet to read"],
    ["header_row", "row with the column names; 1 or more"],
    ["target_table", "Bronze Delta table in lh_bronze"],
    ["load_mode", "REPLACE or FULL (a check)"],
    ["source_tag_rule", ["regex; its capture groups = the tag;", "NULL = file name without .xlsx"]],
    ["is_active", "1 = load it; 0 = switched off"],
    ["description", "free text for people"],
]
LINK_ROWS = [
    ["load_group", "primary key, part 1 (planning, sales)"],
    ["file_id", ["primary key, part 2;", "foreign key to meta.file_registry"]],
    ["is_active", "1 = the link is on"],
]
VIEW_ROWS = [
    ["load_group", "from the link; the run filters on it"],
    ["file_id", "from meta.file_registry"],
    ["file_key", "from meta.file_registry"],
    ["folder_path", "from meta.file_registry"],
    ["file_name_pattern", "from meta.file_registry"],
    ["sheet_name", "from meta.file_registry"],
    ["header_row", "from meta.file_registry"],
    ["target_table", "from meta.file_registry"],
    ["load_mode", "from meta.file_registry"],
    ["source_tag_rule", "'' when the registry holds NULL"],
]
RUN_LOG_ROWS = [
    ["run_log_id", "primary key, identity"],
    ["logged_at_utc", "default: the time of the insert"],
    ["pipeline_run_id", "the run of pl_load_files"],
    ["load_group", "the run's parameter"],
    ["file_id", "from the view row"],
    ["file_key", "from the view row"],
    ["folder_path", "from the view row"],
    ["status", "FAILED (room for LOADED later)"],
    ["error_message", "the error of the Load file step"],
]
BRONZE_ROWS = [
    ["<sheet columns>", ["one per sheet header, in order;", "Delta-safe names: Cost Center",
                         "becomes Cost_Center; all text"]],
    ["_source_file", "name of the loaded file"],
    ["_source_tag", ["tag from source_tag_rule;", "REPLACE deletes by it"]],
    ["_loaded_at", "load time, UTC, as text"],
]


def draw_data_model():
    s = Svg(1240, 775, "Data model: the control tables, the view, the run log and a Bronze table")

    registry = entity(s, 30, 60, [140, 230], ["meta.file_registry", "one row per business file;",
                                               "a new file = a new row, never new code"], REGISTRY_ROWS)
    link = entity(s, 30, 520, [140, 230], ["meta.load_group_file", "which files a load group loads;",
                                           "a file can sit in several groups"], LINK_ROWS)
    view = entity(s, 450, 60, [130, 210], ["meta.v_file_orchestration", "join of both tables on file_id;",
                                           "only active links and active files"], VIEW_ROWS)
    run_log = entity(s, 880, 60, [120, 210], ["meta.run_log", "records one row per failed file;",
                                              "written by meta.usp_log_file_failure"], RUN_LOG_ROWS,
                     kind="changed")
    bronze = entity(s, 880, 445, [120, 210], ["lh_bronze.<target_table>", "one raw table per registered file,",
                                              "e.g. file_sales_targets"], BRONZE_ROWS, kind="ok")

    # The link points at the registry (foreign key on file_id)
    s.arrow([(215, link[1]), (215, bottom_of(registry) + 2)])
    side_label(s, 225, 497, "file_id (foreign key)")
    # Both tables feed the view
    s.arrow([(400, 95), (448, 95)])
    s.arrow([(400, 600), (425, 600), (425, 160), (448, 160)])

    # The view rows drive the pipeline, which runs the notebook
    pipeline = box(s, 450, 450, 340, 88, ["pl_load_files", "Lookup: the view rows of one load group;",
                                          "each row = one nb_load_file run, its",
                                          "columns are the notebook's parameters"])
    s.arrow([(620, bottom_of(view)), (620, 448)])
    side_label(s, 630, 430, "rows of one group")
    notebook = box(s, 450, 590, 340, 88, ["nb_load_file", "finds the newest file matching the pattern,",
                                          "reads the sheet as text, adds lineage,",
                                          "writes target_table (REPLACE or FULL)"])
    s.arrow([(620, 538), (620, 588)])
    side_label(s, 630, 568, "one row per file")

    # A failed file: the pipeline writes the log row
    fail_arrow(s, [(790, 470), (838, 470), (838, 250), (878, 250)])
    s.text(830, 430, ["failed file"], size=11.5, color=FAIL_COLOR, anchor="end")
    # The notebook writes the Bronze table
    s.arrow([(790, 634), (878, 634)])
    side_label(s, 805, 626, "writes")

    note(s, 30, 735, "Rollback of a file or a link: is_active = 0, never a delete. The seed and onboarding "
                     "scripts insert guarded rows with explicit IDs, so they can run again in any environment.")
    note(s, 30, 757, "The pipeline and the notebook hold no file names: every value they use comes from "
                     "one row of meta.v_file_orchestration.")
    s.save(OUT / "04_data_model.svg", auto_legend=True)


# ---------------------------------------------------------------- 05 folder map

FOLDER_COLS = [300, 520, 300]
FOLDERS = [
    ("sql/  T-SQL for the control tables in sqldb_meta (schema meta)", [
        ["01_meta_file_registry.sql", "meta.file_registry: one row per file", "Set-up; read in step 1 (view)"],
        ["02_meta_load_group_file.sql", "meta.load_group_file: which files a load group loads",
         "Set-up; read in step 1 (view)"],
        ["03_v_file_orchestration.sql", "meta.v_file_orchestration: the active files of a group",
         "Step 1: the Lookup reads it"],
        ["04_meta_run_log.sql", "meta.run_log and meta.usp_log_file_failure", "Step 4a: logs a failed file"],
        ["05_seed_file_registry.sql", "five fictitious files in two load groups, guarded",
         "Set-up: the first control rows"],
        ["06_register_new_file_example.sql", "onboarding a new file: two rows, a check, rollback",
         "Adding a file later"],
    ]),
    ("fabric/  Fabric items in git format", [
        ["pl_load_files.DataPipeline/", "parameter load_group; Lookup, ForEach of 10, failure log, check",
         "Steps 1 to 6"],
        ["nb_load_file.Notebook/", "the loader: newest match, text read, lineage, REPLACE or FULL",
         "Step 3, once per file"],
    ]),
    ("tests/  pytest on local Spark; no Excel file is stored", [
        ["conftest.py", "builds the workbooks, in-memory Bronze, run_load_group",
         "Plays steps 1 to 3 locally"],
        ["test_file_pattern_matching.py", "which file is picked, which source tag it gets", "Proves step 3"],
        ["test_excel_read_as_text.py", "every value as text, Delta-safe names, lineage", "Proves step 3"],
        ["test_replace_and_full_writes.py", "REPLACE and FULL never duplicate rows", "Proves step 3"],
        ["test_load_group_run.py", "one bad file fails alone; a new file is only control rows",
         "Proves steps 2 to 4"],
    ]),
    ("Top level and diagrams/", [
        ["README.md", "this guide, section by section", "Reading"],
        ["diagram.md", "the flow as one Mermaid diagram (GitHub renders it)", "Reading"],
        ["diagrams/*.svg", "the pictures in the README", "Reading"],
        ["diagrams/source/diagrams.py", "draws every picture with tools/diagrams/svgkit.py", "Re-drawing"],
    ]),
]


def draw_folder_map():
    s = Svg(1240, 1010, "Folder map: what each file is, and which step it serves")
    top = 60
    for title, rows in FOLDERS:
        body = [["File or folder", "What it is", "Serves"]] + rows
        height = len(body) * 31
        s.container(30, top, 1180, height + 44, title)
        table(s, 60, top + 32, FOLDER_COLS, body)
        top += height + 44 + 18
    note(s, 30, top + 12, "Steps = the numbers in 02_pipeline_run.svg: 1 Lookup, 2 ForEach, 3 Load file, "
                          "4a/4b a failed file, 5 any file failed, 6 fail the run.")
    note(s, 30, top + 34, "Set-up = run once in each environment before the first load.")
    s.h = top + 50
    s.save(OUT / "05_folder_map.svg", auto_legend=True)


# ---------------------------------------------------------------- 06 tests

TEST_ROWS = [
    (["Folder listings in memory", "FY2025 and FY2026_Budget.xlsx, a _copy,", "Budget_notes.txt, a ~$ lock file,",
      "Readme_Budget.xlsx; ages in minutes"],
     ["test_file_pattern_matching.py", "plain Python, no Spark"],
     ["Which file is loaded, and its source tag", "the newest match wins; copies, other names,",
      "other types and lock files are ignored;", "case is ignored; no match raises; four tag",
      "rules; a rule that captures nothing fails"]),
    (["Workbooks built with openpyxl", "a budget with leading zeros, numbers, a", "date, blanks and an empty row; a price",
      "list with two title lines; a header-only", "budget sheet"],
     ["test_excel_read_as_text.py", "local Spark"],
     ["The sheet lands raw", "every column is a string; leading zeros and", "blanks (\"\") survive; header row below title",
      "lines; Delta-safe names in sheet order; a", "header-only sheet gives an empty table;", "lineage columns at the end"]),
    (["Workbooks built with openpyxl", "Sales_Targets_2025 (3 rows), a corrected", "2025 (2 rows), 2026 with an extra",
      "column; price lists 2026-10 and 2026-11"],
     ["test_replace_and_full_writes.py", "local Spark, in-memory Bronze"],
     ["A reload never duplicates rows", "the same file twice: no duplicates; a", "corrected file replaces only its tag;",
      "two years side by side, new column added;", "FULL keeps only the newest; APPEND fails"]),
    (["The four seed rows of the registry", "a forecast with a renamed sheet, a price", "folder with no matching file,",
      "a new Freight_Rates_2026 workbook"],
     ["test_load_group_run.py", "local Spark, in-memory Bronze"],
     ["A whole load group, as the pipeline runs it", "a bad file fails alone, the others load;",
      "JSON results; a new registry row loads", "a new file with no code change; the test",
      "registry matches the seed script"]),
]


def draw_tests():
    s = Svg(1240, 960, "How it is tested: fake data, test module, what it proves")

    box(s, 30, 60, 1180, 88, ["tests/conftest.py builds all the fake data at test time",
                              "make_workbook writes small .xlsx files into a temporary folder and sets their modified "
                              "time; MemoryCatalog holds the Bronze tables",
                              "in memory (exists, delete, append, overwrite); run_load_group plays the pipeline loop. "
                              "The repository conftest.py starts one local Spark",
                              "session and loads the notebook's functions, skipping the cells marked # fabric-only."],
        kind="plain")

    s.text(30, 182, ["Fake data it uses"], size=13, anchor="start", bold_first=True)
    s.text(460, 182, ["Test module"], size=13, anchor="start", bold_first=True)
    s.text(790, 182, ["What it proves"], size=13, anchor="start", bold_first=True)

    top = 195
    for data_lines, module_lines, proof_lines in TEST_ROWS:
        box(s, 30, top, 380, 120, data_lines, kind="existing")
        box(s, 460, top + 25, 280, 70, module_lines)
        box(s, 790, top, 420, 120, proof_lines, kind="ok")
        s.arrow([(410, top + 60), (458, top + 60)])
        s.arrow([(740, top + 60), (788, top + 60)])
        top += 140

    box(s, 30, top + 5, 1180, 70, ["Run from the repository root (Python 3.8 venv with pyspark, pandas, openpyxl, "
                                   "pytest)", r".venv\Scripts\python -m pytest projects/metadata-driven-file-ingestion/tests",
                                   "The T-SQL and the pipeline are not executed; run_load_group plays the pipeline loop."],
        kind="plain")
    s.h = top + 95
    s.save(OUT / "06_tests.svg", auto_legend=True)


# ---------------------------------------------------------------- 07 file pick

LISTING = [
    ["File in planning/budget", "saved", "In this run"],
    ["FY2025_Budget.xlsx", "08:01", "matches, but older"],
    ["FY2026_Budget.xlsx", "08:05", "picked: the newest match"],
    ["FY2026_Budget_copy.xlsx", "08:09", "dropped: name does not match"],
    ["~$FY2026_Budget.xlsx", "08:09", "dropped: Excel lock file"],
    ["Budget_notes.txt", "08:09", "dropped: not an .xlsx file"],
    ["Readme_Budget.xlsx", "08:09", "dropped: name does not match"],
]
TAG_EXAMPLES = [
    ["File name", "source_tag_rule", "Source tag"],
    ["FY2026_Budget.xlsx", r"^(FY\d{4})_", "FY2026"],
    ["FY2026_Forecast_Q2.xlsx", r"^(FY\d{4})_Forecast_(Q[1-4])", "FY2026_Q2"],
    ["Sales_Targets_2025.xlsx", r"_(\d{4})\.xlsx$", "2025"],
    ["Price_List_2026-11.xlsx", "(empty)", "Price_List_2026-11"],
    ["Budget_final.xlsx", r"^(FY\d{4})_", "fails: the rule captures nothing"],
]


def draw_file_pick():
    s = Svg(1240, 830, "nb_load_file: which file is loaded, and which source tag it gets")

    s.text(30, 75, ["Example: file_name_pattern ^FY\\d{4}_Budget\\.xlsx$"], size=13, anchor="start",
           bold_first=True)
    table(s, 30, 88, [200, 60, 230], LISTING, row_kinds=["plain", "ok", "plain", "plain", "plain", "plain"])

    s.container(560, 50, 650, 570, "nb_load_file: find the file, then its tag")
    box(s, 600, 95, 380, 60, ["is_excel_candidate", ".xlsx files only; skips Excel lock files (~$...)"])
    badge(s, 600, 95, "1")
    s.arrow([(520, 125), (598, 125)])
    side_label(s, 528, 117, "listing")
    s.arrow([(790, 155), (790, 183)])
    box(s, 600, 185, 380, 60, ["matching_entries", "the registered regex on the name, ignoring case"])
    badge(s, 600, 185, "2")
    s.arrow([(790, 245), (790, 263)])
    s.decision(790, 300, 260, 72, ["Any file left?"])
    red_arrow(s, [(920, 300), (978, 300)], label="no", label_at=(949, 300))
    box(s, 980, 265, 215, 92, ["FileNotFoundError", "No file matches pattern;", "the file's result is failed",
                               "and the pipeline logs it"], kind="error")
    s.arrow([(790, 336), (790, 368)])
    side_label(s, 800, 357, "yes")
    box(s, 600, 370, 380, 60, ["pick_newest_match", "latest modified time; the name breaks a tie"])
    badge(s, 600, 370, "3")
    s.arrow([(790, 430), (790, 458)])
    box(s, 600, 460, 380, 76, ["derive_source_tag", "capture groups of source_tag_rule joined by _;",
                               "empty rule = file name without .xlsx"])
    badge(s, 600, 460, "4")
    s.arrow([(790, 536), (790, 556)])
    box(s, 600, 558, 380, 50, ["FY2026_Budget.xlsx, source tag FY2026", "then the sheet is read (08_read_as_text)"],
        kind="ok")

    s.text(30, 360, ["Good to know"], size=13, anchor="start", bold_first=True)
    note(s, 30, 385, "Newest = saved last, not the highest year:")
    note(s, 30, 403, "FY2025_Budget.xlsx saved again becomes the newest")
    note(s, 30, 421, "match and is the one loaded.")
    note(s, 30, 447, "One file per run: older matches stay in the folder")
    note(s, 30, 465, "and are not loaded.")
    note(s, 30, 491, "The load mode and the header row are checked")
    note(s, 30, 509, "before a file is picked: an unknown mode fails")
    note(s, 30, 527, "before any file is read.")

    s.text(30, 662, ["Step 4 examples (all in the tests)"], size=13, anchor="start", bold_first=True)
    table(s, 30, 675, [230, 270, 240], TAG_EXAMPLES, row_kinds=["plain", "plain", "plain", "plain", "error"])

    numbers_line(s, 892, "Numbers = execution order inside nb_load_file, before the sheet is read.")
    s.h = 905
    s.save(OUT / "07_file_pick.svg", auto_legend=True)


# ---------------------------------------------------------------- 08 read as text

SHEET = [
    ["Excel row", "A", "B", "C", "D", "E"],
    ["1 (header_row)", "Fiscal Year", "Cost Center", "Amount", "Approved On", "Comment"],
    ["2", "FY2026", "0000100023", "1250 (a number)", "2026-01-05 (a date)", "X"],
    ["3", "FY2026", "0000100024", "980 (a number)", "2026-01-06 (a date)", "(empty)"],
    ["4", "(empty)", "(empty)", "(empty)", "(empty)", "(empty)"],
]
BRONZE_COLS = [120, 125, 80, 170, 95, 190, 120, 200]
BRONZE = [
    ["Fiscal_Year", "Cost_Center", "Amount", "Approved_On", "Comment", "_source_file", "_source_tag", "_loaded_at"],
    ["FY2026", "0000100023", "1250", "2026-01-05 00:00:00", "X", "FY2026_Budget.xlsx", "FY2026",
     "2026-01-15T06:00:00Z"],
    ["FY2026", "0000100024", "980", "2026-01-06 00:00:00", "\"\"", "FY2026_Budget.xlsx", "FY2026",
     "2026-01-15T06:00:00Z"],
]
READ_STEPS = [
    ["Read as text", "every value is a string,", "from the header_row;", "nothing is typed"],
    ["Blanks become \"\"", "an empty cell is a blank", "string, not NULL"],
    ["Delta-safe names", "space , ; { } ( ) = .", "tab and newline become _;", "an empty header: column_<n>"],
    ["Empty rows dropped", "a row with no value at all", "(Excel keeps formatted", "empty rows)"],
    ["Lineage added", "_source_file, _source_tag,", "_loaded_at at the end,", "then REPLACE or FULL"],
]


def draw_read_as_text():
    s = Svg(1240, 700, "From sheet to Bronze rows: read raw, as text, with lineage")

    s.text(30, 75, ["FY2026_Budget.xlsx, sheet Budget, header_row 1"], size=13, anchor="start", bold_first=True)
    table(s, 30, 88, [120, 110, 120, 140, 170, 90], SHEET, row_kinds=["plain", "plain", "plain", "plain"])
    box(s, 830, 88, 380, 150, ["header_row in the registry", "the row that holds the column names.",
                               "The price list has two title lines above", "its header, so its row says 3 and the",
                               "title lines are skipped. Only the names", "change; Silver / Gold type and unpivot."],
        kind="plain")

    s.container(30, 285, 1180, 175, "nb_load_file: read_sheet_as_text, then add_lineage", title_x=560)
    s.arrow([(148, 243), (148, 323)])
    step_w, gap = 196, 40
    for position, lines in enumerate(READ_STEPS):
        x = 50 + position * (step_w + gap)
        box(s, x, 325, step_w, 110, lines)
        badge(s, x, 325, str(position + 1))
        if position < len(READ_STEPS) - 1:
            s.arrow([(x + step_w, 380), (x + step_w + gap - 2, 380)])

    s.text(30, 500, ["lh_bronze.file_budget after the load (every column is a string)"], size=13, anchor="start",
           bold_first=True)
    s.arrow([(1110, 435), (1110, 510)])
    table(s, 30, 513, BRONZE_COLS, BRONZE, row_kinds=["ok", "ok"])

    note(s, 30, 625, "Leading zeros survive (0000100023), numbers keep their written form (1250), a date becomes "
                     "its text, and the empty Excel row 4 is gone.")
    numbers_line(s, 660, "Numbers = execution order inside nb_load_file; the write (REPLACE or FULL) is in "
                         "03_reload_modes.svg.")
    s.h = 675
    s.save(OUT / "08_read_as_text.svg", auto_legend=True)


if __name__ == "__main__":
    draw_at_a_glance()
    draw_architecture()
    draw_pipeline_run()
    draw_reload_modes()
    draw_data_model()
    draw_folder_map()
    draw_tests()
    draw_file_pick()
    draw_read_as_text()
    print("Written to", OUT)

