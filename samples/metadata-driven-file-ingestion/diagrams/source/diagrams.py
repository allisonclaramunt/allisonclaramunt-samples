"""Diagrams of the metadata-driven file ingestion sample, drawn with tools/diagrams/svgkit.py.

    python samples/metadata-driven-file-ingestion/diagrams/source/diagrams.py

Writes 01_architecture.svg, 02_pipeline_run.svg and 03_reload_modes.svg next to this folder.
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
    s = Svg(1240, 680, "Metadata-driven file ingestion: config, pipeline, loader and Bronze")

    # Config database
    s.container(30, 60, 360, 545, "sqldb_meta (config database)")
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
    side_label(s, 668, 311, "one config row per file")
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
    box(s, 890, 60, 320, 70, ["Adding a file: two config rows", "one in meta.file_registry, one in",
                              "meta.load_group_file; no code change"], kind="plain")
    box(s, 890, 512, 320, 70, ["Silver / Gold (not in this sample)", "typing, unpivot, business rules"],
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
    box(s, 420, 235, 400, 70, ["Load file", "runs nb_load_file with the file's config row",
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


if __name__ == "__main__":
    draw_architecture()
    draw_pipeline_run()
    draw_reload_modes()
    print("Written to", OUT)
