"""Draw the diagrams of the CI/CD sample as SVG files.

Run from the repository root:
    python projects/cicd-azure-devops-fabric/diagrams/source/diagrams.py
    python tools/diagrams/render_png.py projects/cicd-azure-devops-fabric/diagrams/*.svg

Writes, next to this folder:
    01_release_flow.svg      one commit from a feature branch to PROD
    02_pipeline_stages.svg   the steps of cd-release.yml, per stage, with the failure paths
    03_config_release.svg    the release of the configuration database inside each stage
    04_data_model.svg        the config tables, their copies and the files that steer a release
    05_folder_map.svg        every folder and file, and the step of the run it serves
    06_tests.svg             each test module, what it proves and the fake data it uses
    07_architecture.svg      what lives in git, in Azure DevOps and in Fabric, per stage
    08_parameter_binding.svg how one DEV item file gets its QA and PROD values
    09_hardcoded_id_check.svg  the decision of find_hardcoded_ids.py for every ID
    10_schedules_per_stage.svg the pipeline schedule: off in git, switched on per stage by two rules

Colours, rules and checklist: tools/diagrams/README.md.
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

    Example: text_width("main", 12.5, True) -> about 30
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
    Example: card(s, 40, 80, 240, 90, ["main", "the merge commit"], kind="existing", step=3)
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
    s.h = int(round(y - 6))
    s.save(str(OUT_DIR / name), auto_legend=True)
    print("wrote", OUT_DIR / name)


# ---------------------------------------------------------------------------
# 01 Release flow
# ---------------------------------------------------------------------------

def draw_release_flow():
    s = Svg(WIDTH, 700, "Release flow: one commit from a feature branch to PROD")

    # Row of the change: developer, pull request with CI, main
    card(s, 35, 95, 240, 100, ["Developer", "*opens a pull request", "from a feature branch", "into main"],
         kind="actor", step=1, person=True)
    card(s, 345, 95, 240, 100, ["ci-validate.yml", "the branch policy of main runs", "5 checks: definitions, names,",
                                "IDs, stage values, unit tests"], step=2)
    card(s, 655, 95, 240, 100, ["main", "merge after green checks", "and a review; the merge",
                                "commit starts cd-release.yml"], kind="existing", step=3)
    s.arrow([(275, 145), (343, 145)])
    s.arrow([(585, 145), (653, 145)], label="merge")

    # Failure of the pull request, and the way back to the developer
    card(s, 345, 245, 240, 80, ["Pull request blocked", "a check failed: main does", "not take the change"],
         kind="error")
    red_arrow(s, [(465, 195), (465, 243)], label="a check fails", label_at=(473, 225), label_anchor="start")
    s.arrow([(345, 285), (155, 285), (155, 197)], label="fix and push again", label_at=(250, 279), dashed=True)

    # The stages of cd-release.yml, in a frame: the same artifact everywhere
    s.container(925, 50, 295, 635, "cd-release.yml")
    s.text(939, 88, ["same artifact = same commit"], size=12, anchor="start", color="#455a64")
    card(s, 955, 105, 240, 95, ["BUILD stage", "checks the merged commit,", "builds sqldb_meta.dacpac,",
                                "publishes one artifact"], step=4)
    s.arrow([(895, 145), (953, 145)])
    card(s, 955, 245, 240, 80, ["DEV stage", "release + post-release checks", "environment fabric-dev"], step=5)
    card(s, 955, 370, 240, 80, ["QA stage", "release + post-release checks", "environment fabric-qa"], step=6)
    card(s, 955, 590, 240, 80, ["PROD stage", "release + post-release checks", "environment fabric-prod"], step=8)
    s.arrow([(1075, 200), (1075, 243)], label="artifact", label_at=(1083, 226), label_anchor="start")
    s.arrow([(1075, 325), (1075, 368)], label="succeeded", label_at=(1083, 351), label_anchor="start")
    s.arrow([(1075, 450), (1075, 588)], label=["waits for", "the approval"], label_at=(1083, 510),
            label_anchor="start")

    # The approver
    card(s, 640, 585, 240, 90, ["Approver", "*approves the release", "on environment fabric-prod"],
         kind="actor", step=7, person=True)
    s.arrow([(880, 630), (953, 630)], label="approves", label_at=(916, 624))

    # A failed stage stops the release
    card(s, 620, 245, 260, 205, ["Release stops", "a failed step or check fails", "its stage, and the later",
                                 "stages never start", "", "the config rows before the", "release stay in the stage's",
                                 "meta_backup copy"], kind="error")
    red_arrow(s, [(955, 285), (882, 285)], label="fails", label_at=(918, 279))
    red_arrow(s, [(955, 410), (882, 410)], label="fails", label_at=(918, 404))

    # Identity: Key Vault, variable group, service principal
    s.text(35, 468, ["Identity: every stage runs as one service principal; no secret in git"], size=12.5,
           anchor="start", bold_first=True, color="#455a64")
    s.db(35, 485, 170, 90, ["Key Vault", "holds the service", "principal's secret"], kind="existing", size=12)
    card(s, 230, 485, 190, 90, ["vg-release-<stage>", "one variable group per", "stage, linked to Key Vault"],
         kind="existing", size=12)
    card(s, 445, 485, 215, 90, ["Release service principal", "SQL steps: service connection",
                                "Python steps: env variables"], kind="existing", size=12)
    s.arrow([(205, 530), (228, 530)])
    s.arrow([(420, 530), (443, 530)])
    s.arrow([(660, 530), (923, 530)], label="runs every stage", label_at=(790, 524), dashed=True)

    finish(s, "01_release_flow.svg", [
        "Numbers in dark circles = the execution order. Dashed frame = the stages cd-release.yml runs. "
        "Dashed arrows = a way back or an identity, not a step."])


# ---------------------------------------------------------------------------
# 02 Pipeline stages
# ---------------------------------------------------------------------------

def draw_pipeline_stages():
    s = Svg(WIDTH, 1150, "cd-release.yml: the steps of each stage, in execution order")

    # BUILD stage: four steps in a row
    s.container(30, 50, 1180, 250, "Stage BUILD (runs once per merge into main)")
    build = [
        ["Checks on the merged commit", "definitions, IDs, stage values,", "unit tests"],
        ["Build sqldb_meta.dacpac", "dotnet build of the", "database project"],
        ["Collect release files", "fabric/, deploy/, sql/release/"],
        ["Publish the release artifact", "artifact \"release\": every", "stage downloads this one"],
    ]
    for i, lines in enumerate(build):
        x = 45 + i * 296
        card(s, x, 90, 262, 70, lines, step=i + 1)
        if i:
            s.arrow([(x - 34, 125), (x - 2, 125)])
    card(s, 45, 215, 558, 65, ["No artifact", "a failed check, test or database build stops BUILD: no stage starts"],
         kind="error")
    red_arrow(s, [(176, 160), (176, 213)], label="fails", label_at=(184, 192), label_anchor="start")
    red_arrow(s, [(472, 160), (472, 213)], label="fails", label_at=(480, 192), label_anchor="start")

    # The artifact goes to the first step of every release stage
    s.arrow([(1064, 160), (1064, 325), (450, 325), (450, 383)], label="the artifact", label_at=(760, 319))

    # Release stages: the same template steps for DEV, then QA, then PROD
    s.container(30, 345, 1180, 790, "Stages DEV, QA, PROD: templates/release-stage.yml, steps 5 to 13",
                title_x=520)
    lane = [
        (400, ["DEV", "fabric-dev", "vg-release-dev"]),
        (530, ["QA", "fabric-qa", "vg-release-qa"]),
        (660, ["PROD", "fabric-prod, after", "the approval"]),
    ]
    for top, lines in lane:
        card(s, 45, top, 170, 75, lines, size=12)
    s.arrow([(130, 475), (130, 528)], label="succeeded", label_at=(138, 506), label_anchor="start")
    s.arrow([(130, 605), (130, 658)], label="succeeded", label_at=(138, 636), label_anchor="start")
    s.text(45, 765, ["Each stage runs steps", "5 to 13 with its own", "environment and", "variable group."],
           size=12, anchor="start", color="#455a64")

    steps = [
        ["Download the release artifact of this run", "the one artifact that BUILD published"],
        ["Install release tools", "fabric-cicd, azure-identity, SqlPackage, SqlServer"],
        ["Back up config rows", "00_backup_config_rows.sql, stamped with the release id"],
        ["Preview the schema change", "SqlPackage DeployReport; the report is kept"],
        ["Publish the schema", "SqlPackage Publish with sqldb_meta.publish.xml"],
        ["Merge config rows", "10_config_rows_merge.sql: idempotent MERGE"],
        ["Publish Fabric items", "deploy.py: fabric-cicd with parameter.yml, orphan cleanup"],
        ["Post-deployment check - items exist", "post_deploy_check.py: every item is in the workspace"],
        ["Post-deployment check - config rows", "20_post_release_checks.sql, read-only"],
    ]
    failures = {
        7: ["Unsafe release id", "THROW 50001 before any copy: the stage fails"],
        8: ["Preview cannot be planned", "the stage fails before any change; the report is kept"],
        9: ["Possible data loss", "BlockOnPossibleDataLoss stops the publish: the stage fails"],
        10: ["Merge error", "one transaction: nothing is merged, the stage fails"],
        11: ["Secret missing", "stops before any item is published: the stage fails"],
        12: ["Item missing", "exit code 1: the stage fails"],
        13: ["Findings in config rows", "empty table, DEV value or broken accent: THROW 50002"],
    }
    top = 390
    for i, lines in enumerate(steps):
        number = i + 5
        card(s, 250, top, 400, 50, lines, step=number)
        if i:
            s.arrow([(450, top - 22), (450, top - 2)])
        if number in failures:
            card(s, 730, top, 465, 50, failures[number], kind="error")
            red_arrow(s, [(650, top + 25), (728, top + 25)], label="fails", label_at=(689, top + 19))
        top += 72
    card(s, 250, top + 8, 400, 55, ["Stage succeeded", "the next stage starts; PROD only after the approval"],
         kind="ok")
    s.arrow([(450, top - 22), (450, top + 6)])

    finish(s, "02_pipeline_stages.svg", [
        "Numbers in dark circles = the execution order. Dashed frames = the BUILD stage, and the stage template that "
        "DEV, QA and PROD each run. Not drawn: checkout and Python set-up steps."])


# ---------------------------------------------------------------------------
# 03 Config release
# ---------------------------------------------------------------------------

def draw_config_release():
    s = Svg(WIDTH, 790, "Release of the configuration database (sqldb_meta) inside each stage")

    s.container(30, 50, 1180, 285, "templates/release-stage.yml: the config database steps (numbers as in the stage diagram)")
    numbers = [7, 8, 9, 10, 13]
    steps = [
        ["Back up config rows", "00_backup_config_rows.sql", "one meta_backup copy per", "table, named by release"],
        ["Preview the schema change", "SqlPackage DeployReport", "with the profile;", "changes nothing"],
        ["Publish the schema", "SqlPackage Publish with", "sqldb_meta.publish.xml", "(settings below)"],
        ["Merge config rows", "10_config_rows_merge.sql", "idempotent MERGE", "(rules below)"],
        ["Post-release checks", "20_post_release_checks.sql", "read-only; fails the", "stage on a finding"],
    ]
    failures = [
        ["Unsafe release id", "THROW 50001: no copy,", "nothing changed"],
        ["Plan fails", "stops before any change;", "the report is kept"],
        ["Possible data loss", "the publish is blocked", "(BlockOnPossibleDataLoss)"],
        ["Any error", "the whole MERGE rolls", "back (one transaction)"],
        ["A finding", "THROW 50002 after the", "findings are listed"],
    ]
    for i, lines in enumerate(steps):
        x = 45 + i * 236
        card(s, x, 90, 206, 100, lines, step=numbers[i], size=12)
        if i:
            s.arrow([(x - 30, 140), (x - 2, 140)])
        card(s, x, 245, 206, 72, failures[i], kind="error", size=12)
        red_arrow(s, [(x + 103, 190), (x + 103, 243)], label="fails", label_at=(x + 111, 222), label_anchor="start")

    # The publish profile, and why indexes are never dropped
    rows = [
        ["Setting in sqldb_meta.publish.xml", "Why"],
        ["DropIndexesNotInSource=False", ["indexes the platform made in one stage", "stay; no drop is ever planned"]],
        ["BlockOnPossibleDataLoss=True", ["a change that could lose config rows", "stops the release instead of running"]],
        [["DropObjectsNotInSource=False", "and the same for permissions", "and role members"],
         ["nothing the stage owns is dropped"]],
        [["ExcludeObjectTypes:", "Users, Logins, Permissions, ..."],
         ["each stage keeps its own access;", "no user or credential travels"]],
    ]
    table_h = s.table(45, 360, [300, 360], rows, size=12)
    card(s, 45, 360 + table_h + 20, 660, 125, [
        "Why DropIndexesNotInSource=False",
        "The platform creates some indexes by itself, in one stage only.",
        "They are not in the database project. With True, SqlPackage plans to",
        "drop them: planning that drop can break the release, even the preview",
        "(step 8), and the drop would undo the platform's own tuning."], kind="plain", size=12)

    # The merge rules and the checks
    card(s, 735, 360, 460, 150, [
        "10_config_rows_merge.sql",
        "matches each row on its business key, never on an identity",
        "updates a row only when a value differs:",
        "a second run changes 0 rows",
        "inserts the rows that are missing",
        "never deletes: rows only in the stage stay",
        "never touches last_load_utc: no full reloads"], size=12)
    card(s, 735, 535, 460, 115, [
        "20_post_release_checks.sql",
        "fails the stage when a config table is empty,",
        "when a value outside DEV still points at DEV,",
        "or when an accent is broken (UTF-8 read as ANSI);",
        "the findings are listed before the THROW"], size=12)

    finish(s, "03_config_release.svg", [
        "Numbers in dark circles = the execution order, as in 02_pipeline_stages. Steps 11 and 12 (Fabric items) "
        "run between 10 and 13.",
        "Dashed frame = the steps of the stage template that touch the config database, in DEV, QA and PROD."])


# ---------------------------------------------------------------------------
# Helpers of the reference diagrams (data model, folder map, tests)
# ---------------------------------------------------------------------------

def text_line(s, x, y, text, size=12, weight=400, color="#263238", anchor="start"):
    """One line of text, left aligned by default."""
    s.parts.append(
        f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="{FONT}" font-size="{size}" '
        f'font-weight="{weight}" fill="{color}">{escape(text)}</text>')


def warn_wide(text, width, size, bold, name):
    """Print a warning when a text is wider than the room it has."""
    if text_width(text, size, bold) > width:
        print("WARNING %s: too wide: %s" % (name, text))


def panel(s, x, y, w, h, title):
    """A solid light panel that groups boxes by where they live (not a pipeline: those get a dashed frame)."""
    s.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="#f1f4f6" '
                   f'stroke="#b0bec5" stroke-width="1.2"/>')
    text_line(s, x + 14, y + 20, title, size=12.5, weight=700, color="#455a64")


def entity(s, x, y, w, name, purpose, columns, kind="new", name_w=130, size=12):
    """A table drawn as a box: its exact name (bold), what it is for, a rule, then one line per column.

    columns = list of (column name, what it holds).
    Example: entity(s, 40, 80, 380, "meta.load_table", ["one row per source table"], [("load_group", "daily")])
    """
    line_h = size + 6
    rule_y = y + 8 + size + len(purpose) * line_h + 9
    h = rule_y - y + 4 + size + (len(columns) - 1) * line_h + 10
    s.box(x, y, w, h, [], kind=kind)
    _, stroke, color = STYLE[kind]
    # Step 1: the name and what the table is for
    top = y + 8 + size
    text_line(s, x + w / 2, top, name, size + 0.5, 700, color, "middle")
    warn_wide(name, w - 14, size + 0.5, True, name)
    for i, line in enumerate(purpose):
        text_line(s, x + w / 2, top + (i + 1) * line_h, line, size, 400, color, "middle")
        warn_wide(line, w - 14, size, False, name)
    # Step 2: a rule, then the columns
    s.parts.append(f'<line x1="{x + 8}" y1="{rule_y}" x2="{x + w - 8}" y2="{rule_y}" stroke="{stroke}" '
                   f'stroke-width="1"/>')
    for j, (column, note) in enumerate(columns):
        base = rule_y + 4 + size + j * line_h
        text_line(s, x + 12, base, column, size, 600, color)
        text_line(s, x + 12 + name_w, base, note, size, 400, color)
        warn_wide(column, name_w - 6, size, True, name)
        warn_wide(note, w - 24 - name_w, size, False, name)
    return (x, y, w, h)


FOLDER_COLUMNS = (16, 330, 880)  # x offsets inside a folder box: name, what it is, when it is used


def folder_box(s, x, y, w, folder, purpose, rows, kind="new"):
    """One folder: its name and purpose on the first line, then one line per file: name, what it is, when it is used.

    Returns the height of the box.
    Example: folder_box(s, 30, 200, 1180, "deploy/", "release scripts", [("deploy.py", "publishes", "step 11")])
    """
    line_h = 21
    head = 32
    h = head + len(rows) * line_h + 8
    s.box(x, y, w, h, [], kind=kind)
    _, stroke, color = STYLE[kind]
    # Step 1: the folder line
    text_line(s, x + 16, y + 22, folder, 13.5, 700, color)
    text_line(s, x + 16 + text_width(folder, 13.5, True) + 10, y + 22, purpose, 12.5, 400, color)
    s.parts.append(f'<line x1="{x + 8}" y1="{y + head}" x2="{x + w - 8}" y2="{y + head}" stroke="{stroke}" '
                   f'stroke-width="1"/>')
    # Step 2: one line per file
    widths = (FOLDER_COLUMNS[1] - FOLDER_COLUMNS[0] - 10, FOLDER_COLUMNS[2] - FOLDER_COLUMNS[1] - 10,
              w - FOLDER_COLUMNS[2] - 10)
    for i, row in enumerate(rows):
        base = y + head + 16 + i * line_h
        for c, cell in enumerate(row):
            text_line(s, x + FOLDER_COLUMNS[c], base, cell, 12, 600 if c == 0 else 400, color)
            warn_wide(cell, widths[c], 12, c == 0, folder)
    return h


def folder_header(s, x, y):
    """The column titles above the folder boxes."""
    for offset, title in zip(FOLDER_COLUMNS, ("Folder / file", "What it is", "When it is used")):
        text_line(s, x + offset, y, title, 12.5, 700, "#455a64")


# ---------------------------------------------------------------------------
# 04 Data model
# ---------------------------------------------------------------------------

def draw_data_model():
    s = Svg(WIDTH, 966, "Data model: the control tables, their copies and the files that steer a release")

    # Panel A: the config database, schema meta
    panel(s, 30, 52, 1180, 290, "sqldb_meta: the config database of every stage (schema from sql/schema/, "
                                "rows from sql/release/)")
    load_table = entity(s, 45, 85, 380, "meta.load_table", [
        "one row per source table to load;", "business key: source_system + source_table"], [
        ("load_table_id", "identity key; differs per stage"),
        ("load_group", "daily: the rows pl_daily_load reads"),
        ("source_system", "SYS_A or SYS_B"),
        ("source_table", "KNA1, MARA"),
        ("target_table", "customer, material: the target name"),
        ("is_active", "1 = the pipeline loads it"),
        ("release_scope", "RELEASE travels; DEV (default) stays"),
        ("last_load_utc", "stage's own load state; not released"),
    ], name_w=115)
    column_map = entity(s, 505, 85, 340, "meta.column_map", [
        "one row per source column and its target", "name; primary key = business key"], [
        ("source_system", "primary key, part 1"),
        ("source_table", "primary key, part 2"),
        ("source_column", "primary key, part 3: KUNNR"),
        ("target_column", "customer_code"),
        ("release_scope", "RELEASE travels; DEV stays"),
    ], name_w=115)
    s.arrow([(505, 175), (427, 175)], label="belongs to", label_at=(466, 175))
    card(s, 880, 85, 315, 230, [
        "How a release treats these rows",
        "*10_config_rows_merge.sql (step 10)",
        "matches the business key, never the identity;",
        "updates a row only when a value differs;",
        "inserts the missing rows; never deletes;",
        "never touches last_load_utc; the rows it",
        "writes get release_scope RELEASE",
        "*20_post_release_checks.sql (step 13)",
        "no empty table, no DEV value outside DEV,",
        "no broken accent"], kind="plain", size=12)

    # Row 2: what is made from the config rows
    y2 = 410
    marker = entity(s, 45, y2, 380, "dbo.release_marker", [
        "a table in lh_gold: nb_hello_gold appends", "one row per run"], [
        ("table_name", "the target_table it ran for"),
        ("release_id", "the release that ran it"),
        ("run_utc", "when it ran (UTC)"),
    ], kind="changed", name_w=100)
    s.arrow([(235, load_table[1] + load_table[3]), (235, y2 - 2)],
            label=["pl_daily_load: one notebook run", "per active target_table"], label_at=(245, 364),
            label_anchor="start")
    card(s, 505, y2, 340, 120, [
        "meta_backup.<table>_<release_id>",
        "in sqldb_meta: a full copy of each config",
        "table, made before any change (step 7),",
        "e.g. load_table_rel_20261128_1;",
        "a re-run of the release keeps the first copy"], kind="changed", size=12)
    s.arrow([(675, 342), (675, y2 - 2)], label="both tables", label_at=(685, 378), label_anchor="start")
    card(s, 880, y2, 315, 120, [
        "config_export/<table>.csv",
        "on the branch config-export: one file per",
        "config table, sorted by its key, UTF-8;",
        "committed only when a row changed"], kind="changed", size=12)
    s.arrow([(1037, 342), (1037, y2 - 2)], label="both tables, Mondays", label_at=(1047, 378),
            label_anchor="start")

    # Panel B: the files in git that steer a release
    yb = 580
    panel(s, 30, yb, 1180, 366, "Files in git that steer a release (deploy/ and fabric/)")
    parameter = entity(s, 45, yb + 35, 400, "deploy/parameter.yml", [
        "fabric-cicd find_replace: one entry per", "DEV value in the item files (7 entries)"], [
        ("find_value", "the DEV value, or a regex"),
        ("replace_value", "one value each for DEV, QA, PROD"),
        ("filters", "item_type, item_name, file_path"),
        ("entries", "5 for IDs and the host (see 08);"),
        ("", "2 for the schedule pair (see 10)"),
    ], name_w=110)
    environments = entity(s, 485, yb + 35, 340, "deploy/environments.yml", [
        "one block per stage: DEV, QA, PROD"], [
        ("workspace_id", "where the items are published"),
        ("workspace_name", "shown in the release log only"),
        ("exclude_items", "names the stage leaves out"),
    ], name_w=120)
    platform = entity(s, 865, yb + 35, 330, "fabric/<item>/.platform", [
        "one per item folder; read by the", "checks and by post_deploy_check.py"], [
        ("type", "Notebook or DataPipeline"),
        ("displayName", "equals the folder name"),
        ("logicalId", "the item's ID inside git"),
    ], name_w=100)
    y_items = 845
    card(s, 45, y_items, 1150, 84, [
        "fabric/<item>/notebook-content.py, pipeline-content.json and .schedules",
        "hold the DEV values, as the git-synced DEV workspace stores them: the notebook's default lakehouse and its",
        "workspace; the pipeline's data workspace, SQL endpoint ID and host, the items workspace and the notebook's logicalId;",
        "the daily schedule of pl_daily_load, committed switched off (enabled false + enabledControlType UserDisabled)"],
        size=12)
    bottom = parameter[1] + parameter[3]
    s.arrow([(245, bottom), (245, y_items - 2)], label="find_value = a DEV value in them",
            label_at=(255, bottom + 30), label_anchor="start")
    bottom = environments[1] + environments[3]
    s.arrow([(655, bottom), (655, y_items - 2)], label="workspace_id = where they go",
            label_at=(665, bottom + 30), label_anchor="start")
    bottom = platform[1] + platform[3]
    s.arrow([(985, bottom), (985, y_items - 2)], label=["logicalId: how the pipeline", "calls the notebook"],
            label_at=(995, bottom + 22), label_anchor="start")

    finish(s, "04_data_model.svg", [
        "Grey panels = where the tables and files live. Step numbers as in 02_pipeline_stages. "
        "Bold column = column name; next to it, what it holds."])


# ---------------------------------------------------------------------------
# 05 Folder map
# ---------------------------------------------------------------------------

def draw_folder_map():
    s = Svg(WIDTH, 1215, "Folder map: every folder and file, and when a run uses it")

    # The phases the step numbers refer to
    phases = [
        (["Pull request", "ci-validate.yml: PR 1 to PR 5"], "new"),
        (["BUILD stage", "cd-release.yml: steps 1 to 4"], "new"),
        (["DEV, then QA, then PROD", "release-stage.yml: steps 5 to 13"], "new"),
        (["In each workspace", "pl_daily_load runs nb_hello_gold"], "new"),
        (["Every Monday", "weekly-config-export.yml"], "new"),
    ]
    for i, (lines, kind) in enumerate(phases):
        x = 30 + i * 240
        card(s, x, 55, 220, 56, lines, kind=kind, size=12)
        if i in (1, 2):
            s.arrow([(x - 20, 83), (x - 2, 83)])
    s.arrow([(730, 83), (748, 83)], dashed=True)

    y = 150
    folder_header(s, 30, y)
    groups = [
        ("fabric/", "the Fabric items, as the git-synced DEV workspace stores them (DEV IDs inside)", [
            ("nb_hello_gold.Notebook/", "appends one release marker row per run to lh_gold",
             "PR 1-3, BUILD 1; published at step 11"),
            ("pl_daily_load.DataPipeline/", "reads meta.load_table, runs the notebook per table, counts markers",
             "PR 1-3, BUILD 1; published at step 11"),
            ("pl_daily_load.DataPipeline/.schedules", "daily at 02:00, committed switched off",
             "git sync of DEV; step 11 per stage"),
        ]),
        ("deploy/", "the release scripts and the values per stage", [
            ("parameter.yml", "find_replace: the QA and PROD value of each DEV value; the schedule pair",
             "PR 3-4, BUILD 1, step 11"),
            ("environments.yml", "target workspace and item exclusions per stage", "steps 11 and 12"),
            ("deploy.py", "publishes the items with fabric-cicd, then removes orphans", "step 11"),
            ("post_deploy_check.py", "every released item exists in the stage's workspace (REST API)", "step 12"),
            ("fabric_release_config.py", "reads the stage settings; builds the service principal credential",
             "steps 11 and 12"),
            ("schedule_rules.py", "applies the schedule rules per stage; checks the pair Fabric checks",
             "PR 5, BUILD 1 (tests)"),
        ]),
        ("checks/", "the CI checks: standard library only, no secret needed", [
            ("check_item_definitions.py", ".platform, notebook header and pipeline JSON parse; no shared logicalId",
             "PR 1, BUILD 1"),
            ("check_item_names.py", "nb_ / pl_ / sm_ prefix, lower-case snake case, displayName = folder",
             "PR 2"),
            ("find_hardcoded_ids.py", "every GUID in an item file is a find_value or a logicalId",
             "PR 3, BUILD 1"),
            ("check_parameter_coverage.py", "every entry has a DEV, QA and PROD value; no find_value twice",
             "PR 4, BUILD 1"),
            ("fabric_repo.py", "shared reader of the item folders and of parameter.yml", "PR 1-4, BUILD 1"),
        ]),
        ("pipelines/", "the Azure DevOps pipelines", [
            ("ci-validate.yml", "pull-request validation, started by the branch policy of main", "PR 1-5"),
            ("cd-release.yml", "BUILD once, then DEV, QA, PROD with the same artifact", "steps 1-4, then each stage"),
            ("templates/release-stage.yml", "the steps every stage runs, as a deployment job", "steps 5-13"),
            ("weekly-config-export.yml", "config rows to CSV files on the branch config-export",
             "Mondays 04:00 UTC"),
        ]),
        ("sql/", "the database project of sqldb_meta and its release scripts", [
            ("sqldb_meta.sqlproj", "dotnet build turns schema/ into sqldb_meta.dacpac", "BUILD 2"),
            ("schema/01_ to 03_*.sql", "schema meta, meta.load_table, meta.column_map",
             "BUILD 2; published at step 9"),
            ("release/sqldb_meta.publish.xml", "SqlPackage profile: never drops what the stage owns",
             "steps 8 and 9"),
            ("release/00_backup_config_rows.sql", "copies each config table to meta_backup", "step 7"),
            ("release/10_config_rows_merge.sql", "idempotent MERGE of the rows that travel", "step 10"),
            ("release/20_post_release_checks.sql", "read-only checks of the config rows", "step 13"),
        ]),
        ("tests/", "pytest, pure Python (see 06_tests)", [
            ("conftest.py", "loads each module under its own name; writes fake item folders", "PR 5, BUILD 1"),
            ("test_cicd_*.py (6 modules)", "the checks, deploy.py, the post-deployment check, pipeline files, schedules",
             "PR 5, BUILD 1"),
        ]),
    ]
    y += 12
    for folder, purpose, rows in groups:
        y += folder_box(s, 30, y, 1180, folder, purpose, rows) + 12
    y += folder_box(s, 30, y, 1180, "documentation", "read by people, never by a run", [
        ("README.md", "this sample explained, diagram by diagram", "-"),
        ("diagram.md", "the release flow as a Mermaid chart", "-"),
        ("diagrams/", "these pictures; source/diagrams.py draws them", "-"),
    ], kind="plain") + 12
    s.h = y + 8
    finish(s, "05_folder_map.svg", [
        "Step numbers = the execution order of 02_pipeline_stages (BUILD 1 to 4, then 5 to 13 in each stage). "
        "PR 1 to PR 5 = the order of the",
        "pull-request checks in ci-validate.yml. Dashed arrow: the pipeline runs on its own, after a release. "
        "White = documentation, never used by a run."])


# ---------------------------------------------------------------------------
# 06 Tests
# ---------------------------------------------------------------------------

def list_card(s, x, y, w, h, title, items, kind="ok", size=12):
    """A box with a bold title and left-aligned lines; a line that starts with '- ' gets a bullet,
    any other line continues the bullet above it.

    Example: list_card(s, 40, 80, 500, 90, "Hard-coded IDs are caught", ["- a planted GUID is flagged"])
    """
    s.box(x, y, w, h, [], kind=kind)
    _, _, color = STYLE[kind]
    line_h = size + 5.5
    top = y + (h - (1 + len(items)) * line_h) / 2 + size
    text_line(s, x + 14, top, title, size + 0.5, 700, color)
    warn_wide(title, w - 28, size + 0.5, True, title)
    for i, item in enumerate(items):
        base = top + (i + 1) * line_h
        if item.startswith("- "):
            text_line(s, x + 16, base, "\u2022", size, 700, color)
            item = item[2:]
        text_line(s, x + 28, base, item, size, 400, color)
        warn_wide(item, w - 40, size, False, title)
    return (x, y, w, h)


def draw_tests():
    s = Svg(WIDTH, 1140, "Tests: each module, what it proves and the fake data it uses")

    # Column titles
    for x, title in ((30, "Fake data it uses"), (400, "Test module"), (690, "What it proves")):
        text_line(s, x, 72, title, 13, 700, "#455a64")

    rows = [
        ("A fake repository in a temp folder",
         ["- nb_a, and pl_a that calls it by logicalId", "- a parameter.yml with one entry",
          "- a planted all-zero GUID ending in 00ff"],
         ["test_cicd_hardcoded_ids.py", "find_hardcoded_ids.py"],
         "Hard-coded IDs are caught",
         ["- parameterised IDs and logicalIds pass",
          "- a planted GUID is flagged with its file and line number",
          "- an upper-case GUID still matches its parameter",
          "- main returns exit code 1 on a finding; every GUID of a line is found",
          "- the sample's own items hold no hard-coded ID"]),
        ("Parameter files as text",
         ["- one complete, one without PROD", "- entries as small dicts", "- the sample's deploy/parameter.yml"],
         ["test_cicd_parameter_coverage.py", "check_parameter_coverage.py,", "fabric_repo.py"],
         "Every stage has a value",
         ["- the reader reads the entries, the stage values and item_type",
          "- a complete file passes; a missing PROD fails and names the entry",
          "- an empty stage value, a find_value listed twice (any case) and an",
          "  empty file fail; main returns 1 when PROD is missing",
          "- the sample's parameter.yml has 7 complete entries"]),
        ("Names and fake item folders",
         ["- lists of valid and invalid names", "- item folders in a temp folder with a",
          "  wrong displayName, broken JSON, no", "  notebook header, a shared logicalId"],
         ["test_cicd_item_names.py", "check_item_names.py,", "check_item_definitions.py"],
         "Names follow the rules and items parse",
         ["- valid names pass; invalid ones fail: upper case, hyphens, a double",
          "  or trailing underscore, no prefix, another type's prefix, an unknown type",
          "- the wrong-prefix message names the expected prefix",
          "- displayName must equal the folder name",
          "- broken pipeline JSON, a notebook without the Fabric header and",
          "  a shared logicalId are reported; the sample's items pass"]),
        ("Mocks of the release tools",
         ["- a fake fabric_cicd that records every call", "- a fake azure.identity credential",
          "- SP_ variables with test values", "- a temp environments.yml", "- fake pages of the Fabric API"],
         ["test_cicd_deploy.py", "deploy.py,", "fabric_release_config.py,", "post_deploy_check.py"],
         "The release script calls fabric-cicd right",
         ["- per stage: workspace, stage name, item folder, item types, credential",
          "- publish, then orphan cleanup, on one workspace, both with ^$",
          "- imports without fabric-cicd; an unknown stage is rejected",
          "- a missing secret stops before publishing; the message names the",
          "  variable, never its value; exclusions match exact names only",
          "- the post-deployment check follows continuation pages and reports",
          "  a missing item; an excluded item is not expected"]),
        ("No fake data",
         ["- the sample's own pipeline YAML,", "  SQL and XML files, read as text"],
         ["test_cicd_pipeline_files.py", "pipelines/, sql/release/,", "deploy/*.yml"],
         "The pipeline files have the right shape",
         ["- YAML: no tabs, even indentation",
          "- stages BUILD, DEV, QA, PROD in order, each with its own environment",
          "  and variable group; one artifact, only from main",
          "- stage steps in order: backup, preview, publish, merge, items, checks",
          "- secrets mapped from the variable group; CI needs no secret",
          "- weekly export: Monday cron, UTF-8, commit only after a change",
          "- publish profile: DropIndexesNotInSource False, BlockOnPossibleDataLoss True",
          "- MERGE never deletes and never touches last_load_utc; the backup",
          "  checks the release id and keeps an existing backup"]),
        ("Schedule files as text",
         ["- the project's .schedules and parameter.yml", "- small .schedules texts: on, off,",
          "  a mismatched pair, three schedules", "- the two rules as dicts"],
         ["test_cicd_schedules.py", "schedule_rules.py"],
         "Each stage gets a schedule Fabric accepts",
         ["- git holds the schedule off, as a valid pair",
          "- release per stage: DEV off, QA on, PROD off; pair valid; time kept",
          "- a file committed switched on still gets each stage's value",
          "- a pair that does not match is reported, with Fabric's message",
          "- a rule for another pipeline, or another file, changes nothing",
          "- a rule changes every schedule of the file"]),
    ]
    y = 90
    for fake_title, fake, module, proves_title, proves in rows:
        h = (max(len(proves), len(fake), len(module) - 1) + 1) * 17.5 + 22
        list_card(s, 30, y, 330, h, fake_title, fake, kind="existing")
        card(s, 400, y, 250, h, module, kind="new", size=12)
        list_card(s, 690, y, 520, h, proves_title, proves, kind="ok")
        s.arrow([(360, y + h / 2), (398, y + h / 2)])
        s.arrow([(650, y + h / 2), (688, y + h / 2)])
        y += h + 18

    card(s, 30, y + 4, 1180, 74, [
        "tests/conftest.py",
        "load_sample_module loads a module of the sample by its path, under a name no other sample uses;",
        "item_writer writes a fake item folder (.platform + content files). No Spark, no Fabric, no network, no YAML library."],
        kind="new", size=12)
    card(s, 30, y + 96, 1180, 56, [
        "Run from the repository root",
        r".venv\Scripts\python -m pytest projects/cicd-azure-devops-fabric/tests"], kind="plain", size=12.5)
    s.h = int(y + 172)
    finish(s, "06_tests.svg", [
        "Arrows: the fake data feeds the module; the module proves the results on the right. "
        "The same tests run as PR check 5 and in BUILD step 1."])


# ---------------------------------------------------------------------------
# 07 Architecture
# ---------------------------------------------------------------------------

def draw_architecture():
    s = Svg(WIDTH, 690, "Architecture: what lives in git, in Azure DevOps and in Fabric")

    lanes = [95, 195, 295]  # top of the boxes in lanes 1 to 3
    # Git repository
    panel(s, 30, 52, 260, 335, "Git repository (Azure Repos)")
    card(s, 45, lanes[0], 230, 70, ["feature branch", "a developer pushes one change", "and opens a pull request"],
         kind="existing", size=12)
    card(s, 45, lanes[1], 230, 70, ["main", "takes a change only through", "a green, reviewed pull request"],
         kind="existing", size=12)
    card(s, 45, lanes[2], 230, 70, ["config-export", "branch: a dated, diffable", "history of the config rows"],
         kind="changed", size=12)

    # Azure DevOps
    panel(s, 400, 52, 360, 600, "Azure DevOps project")
    card(s, 415, lanes[0], 330, 70, ["ci-validate.yml", "runs on every pull request into main",
                                     "(branch policy); needs no secret"], size=12)
    card(s, 415, lanes[1], 330, 70, ["cd-release.yml", "starts on every merge into main: BUILD",
                                     "once, then DEV, QA and PROD"], size=12)
    card(s, 415, lanes[2], 330, 70, ["weekly-config-export.yml", "Mondays 04:00 UTC: the config rows",
                                     "of DEV to CSV files"], size=12)
    card(s, 415, 395, 330, 70, ["fabric-dev, fabric-qa, fabric-prod", "Azure DevOps environments, one per stage;",
                                "fabric-prod waits for a named approver"], kind="existing", size=12)
    card(s, 415, 495, 330, 62, ["vg-release-<stage>", "a variable group per stage, linked to Key Vault"],
         kind="existing", size=12)
    card(s, 415, 577, 330, 56, ["<service-connection>", "the service connection of the SQL steps"],
         kind="existing", size=12)

    # Fabric, per stage
    panel(s, 860, 52, 350, 335, "Microsoft Fabric: one set per stage")
    card(s, 875, lanes[0], 320, 70, ["Items workspace", "nb_hello_gold, pl_daily_load;",
                                     "its ID per stage in environments.yml"], kind="existing", size=12)
    card(s, 875, lanes[1], 320, 70, ["lh_gold", "lakehouse of the data workspace;",
                                     "its IDs per stage in parameter.yml"], kind="existing", size=12)
    s.db(875, lanes[2] - 5, 320, 80, ["sqldb_meta", "schema meta and meta_backup;", "its schema is in sql/schema/"],
         kind="new", size=12)

    # Lane 1: the pull request; lane 2: the release; lane 3: the weekly export
    s.arrow([(275, 125), (413, 125)], label="pull request", label_at=(344, 125))
    s.arrow([(415, 150), (345, 150), (345, 215), (277, 215)], dashed=True)
    s.arrow([(275, 245), (413, 245)], label=["every merge", "starts it"], label_at=(344, 241))
    s.arrow([(745, 230), (858, 230)], label=["DEV, then QA,", "then PROD"], label_at=(802, 226))
    s.arrow([(875, 335), (747, 335)], label=["DEV config", "rows"], label_at=(811, 331))
    s.arrow([(415, 335), (277, 335)], label=["CSV, when a", "row changed"], label_at=(346, 331))

    # Identity
    s.db(30, 480, 260, 92, ["Key Vault", "holds the service", "principal's secret"], kind="existing", size=12)
    s.arrow([(290, 526), (413, 526)], label="the secret", label_at=(351, 520))
    card(s, 875, 495, 320, 138, ["Release service principal", "one identity for every step;",
                                 "Python steps: tenant, app ID and", "secret from the variable group;",
                                 "SQL steps: the service connection"], kind="existing", size=12)
    s.arrow([(745, 526), (873, 526)], label="Python steps", label_at=(809, 520))
    s.arrow([(745, 605), (873, 605)], label="SQL steps", label_at=(809, 599))
    s.arrow([(1035, 495), (1035, 389)], dashed=True, label=["makes every change", "in each stage"],
            label_at=(1045, 438), label_anchor="start")

    finish(s, "07_architecture.svg", [
        "Grey panels = where an item lives. Solid arrows = what starts or feeds what; dashed = the merge after a green "
        "pull request, and the identity.",
        "DEV, QA and PROD each have their own items workspace, lh_gold and sqldb_meta. No person and no secret is in git."])


# ---------------------------------------------------------------------------
# 08 Parameter binding
# ---------------------------------------------------------------------------

def draw_parameter_binding():
    s = Svg(WIDTH, 1000, "Stage values: how one DEV item file gets its QA and PROD values")

    # The parameter file as a table
    text_line(s, 30, 66, "deploy/parameter.yml: one find_replace entry per DEV value (IDs shortened: 0000...a001 "
                         "= 00000000-0000-0000-0000-00000000a001)", 12.5, 700, "#37474f")
    rows = [
        ["find_value (in the item files)", "What it is", "DEV", "QA", "PROD"],
        ["0000...a100", "items workspace (the notebook call)", "$workspace.id", "$workspace.id", "$workspace.id"],
        ["0000...a001", "data workspace that holds lh_gold", "0000...a001", "0000...b001", "0000...c001"],
        ["0000...a002", "lh_gold lakehouse", "0000...a002", "0000...b002", "0000...c002"],
        ["0000...a003", "lh_gold SQL endpoint (item ID)", "0000...a003", "0000...b003", "0000...c003"],
        ["gold-dev.sql.example.com", "lh_gold SQL endpoint host (pipelines)", "gold-dev.sql.example.com",
         "gold-qa.sql.example.com", "gold-prod.sql.example.com"],
    ]
    table_h = s.table(30, 78, [200, 270, 236, 237, 237], rows, size=12, pad=6)
    note_y = 78 + table_h + 20
    text_line(s, 30, note_y, "$workspace.id = the ID of the workspace being deployed to. "
                             "logicalIds (item to item) are swapped by fabric-cicd itself and need no entry.",
              12, 400, NOTES_COLOR)

    # The flow: item file, deploy.py inside a dashed frame, the released item
    top = note_y + 40
    card(s, 30, top + 40, 250, 200, [
        "pl_daily_load.DataPipeline", "in git, with the DEV values:", "data workspace 0000...a001",
        "SQL endpoint 0000...a003", "host gold-dev.sql.example.com", "notebook call: workspace",
        "0000...a100, notebookId", "0000...7001 (a logicalId)"], step=1, size=12)
    s.container(320, top, 600, 560, "deploy.py --environment QA (step 11 of the QA stage)")
    card(s, 345, top + 40, 550, 70, ["Read environments.yml, block QA",
                                     "workspace_id 0000...b100, exclude_items [] (nothing excluded)",
                                     "a missing SP_ variable stops here, before anything is published"],
         step=2, size=12)
    s.decision(620, top + 185, 300, 96, ["exclude_items", "empty?"])
    card(s, 345, top + 260, 240, 70, ["^$", "a pattern that matches", "no item name"], kind="new", size=12)
    card(s, 655, top + 260, 240, 70, ["^(nb_a|pl_b)$", "exact names only: nb_a", "never excludes nb_a_v2"],
         kind="new", size=12)
    s.arrow([(620, top + 110), (620, top + 135)])
    s.arrow([(470, top + 185), (465, top + 185), (465, top + 258)], label="yes", label_at=(452, top + 225),
            label_anchor="end")
    s.arrow([(770, top + 185), (775, top + 185), (775, top + 258)], label="no", label_at=(785, top + 225),
            label_anchor="start")
    card(s, 345, top + 365, 550, 70, ["FabricWorkspace(environment = \"QA\")",
                                      "picks the QA column of parameter.yml for every find_value",
                                      "item types in scope: Notebook, DataPipeline"], step=3, size=12)
    s.arrow([(465, top + 330), (465, top + 363)])
    s.arrow([(775, top + 330), (775, top + 363)])
    card(s, 345, top + 465, 550, 70, ["publish_all_items, then unpublish_all_orphan_items",
                                      "writes every item with the QA values; then deletes items that left git,",
                                      "both with the same exclusion pattern"], step=4, size=12)
    s.arrow([(620, top + 435), (620, top + 463)])
    s.arrow([(155, top + 240), (155, top + 500), (343, top + 500)], label="its item files",
            label_at=(250, top + 500))

    card(s, 960, top + 465, 250, 130, [
        "pl_daily_load in QA", "data workspace 0000...b001", "SQL endpoint 0000...b003",
        "host gold-qa.sql.example.com", "notebook call: QA workspace", "and nb_hello_gold's QA ID"], kind="ok", size=12)
    s.arrow([(895, top + 500), (958, top + 500)])

    card(s, 960, top + 40, 250, 200, [
        "Why never an empty pattern", "an empty exclusion pattern",
        "matches every item; on older", "fabric-cicd versions it", "silently turns off the",
        "orphan cleanup. \"^$\" is", "used instead."], kind="plain", size=12)

    # The guard on the pull request
    gy = top + 615
    card(s, 30, gy, 1180, 60, [
        "check_parameter_coverage.py (PR 4, BUILD 1)",
        "a stage without a value would keep the DEV value in that stage, silently: every entry needs a non-empty DEV, "
        "QA and PROD value, once"], kind="error", size=12)
    s.h = gy + 78
    finish(s, "08_parameter_binding.svg", [
        "Numbers in dark circles = the execution order. Dashed frame = what deploy.py runs in one stage; "
        "DEV and PROD run the same with their own column."])


# ---------------------------------------------------------------------------
# 09 Hard-coded ID check
# ---------------------------------------------------------------------------

def draw_hardcoded_id_check():
    s = Svg(WIDTH, 900, "find_hardcoded_ids.py: may this ID stay in an item file?")

    s.container(30, 52, 700, 800, "find_hardcoded_ids.py fabric deploy/parameter.yml (PR 3 and BUILD 1)")
    cx = 380
    card(s, 95, 90, 570, 74, ["Collect the allowed IDs, in lower case",
                              "every find_value of parameter.yml, and",
                              "every logicalId of the items' .platform files"], step=1, size=12)
    s.arrow([(cx, 164), (cx, 192)])
    card(s, 95, 194, 570, 56, ["Read every file of every item folder",
                               "line by line; every GUID, in any case"], step=2, size=12)
    s.arrow([(cx, 250), (cx, 295)])

    # The loop over the GUIDs found
    panel(s, 50, 268, 660, 400, "For every GUID found (steps 3 and 4)")
    s.decision(cx, 345, 270, 96, ["3. a find_value of", "parameter.yml?"])
    card(s, 545, 312, 150, 66, ["Allowed", "replaced per stage", "at release"], kind="ok", size=12)
    s.arrow([(515, 345), (543, 345)], label="yes", label_at=(529, 339))
    s.arrow([(cx, 393), (cx, 425)], label="no", label_at=(cx + 10, 414), label_anchor="start")
    s.decision(cx, 475, 270, 96, ["4. the logicalId of an", "item in this folder?"])
    card(s, 545, 442, 150, 66, ["Allowed", "fabric-cicd swaps it", "for the deployed ID"], kind="ok", size=12)
    s.arrow([(515, 475), (543, 475)], label="yes", label_at=(529, 469))
    s.arrow([(cx, 523), (cx, 563)], label="no", label_at=(cx + 10, 548), label_anchor="start")
    card(s, 95, 565, 570, 84, ["Finding", "HARD-CODED ID <file>:<line> <GUID>",
                               "(add it to parameter.yml or use a logicalId)",
                               "it would reach QA and PROD still pointing at DEV"], kind="error", size=12)

    s.arrow([(cx, 668), (cx, 696)], label="after the last GUID", label_at=(cx + 10, 692), label_anchor="start")
    s.decision(cx, 740, 240, 86, ["5. any finding?"])
    card(s, 545, 762, 170, 74, ["Exit code 1", "the pull request is", "blocked; BUILD fails"], kind="error", size=12)
    card(s, 45, 762, 170, 74, ["Exit code 0", "Hard-coded IDs", "found: 0"], kind="ok", size=12)
    red_arrow(s, [(500, 740), (630, 740), (630, 760)], label="yes", label_at=(565, 734))
    s.arrow([(260, 740), (130, 740), (130, 760)], label="no", label_at=(195, 734))

    # Examples on the right
    text_line(s, 760, 72, "Examples from this sample", 13, 700, "#455a64")
    rows = [
        ["ID in an item file", "Why", "Result"],
        [["0000...a002", "nb_hello_gold:", "default lakehouse"], ["a find_value", "(lh_gold)"], "allowed (3)"],
        [["0000...a001", "pl_daily_load:", "data workspace"], ["a find_value"], "allowed (3)"],
        [["0000...7001", "pl_daily_load:", "notebookId"], ["the logicalId of", "nb_hello_gold"], "allowed (4)"],
        [["0000...00ff", "planted by a test", "on line 2"], ["neither"], ["flagged with", "file and line"]],
    ]
    s.table(760, 84, [160, 140, 150], rows, size=12, pad=7, row_kinds=["ok", "ok", "ok", "error"])
    card(s, 760, 405, 450, 112, [
        "Only GUIDs are scanned",
        "a host name such as gold-dev.sql.example.com is",
        "not a GUID: it is listed in parameter.yml by hand,",
        "and check_parameter_coverage.py proves that it",
        "has a value for every stage"], kind="plain", size=12)

    finish(s, "09_hardcoded_id_check.svg", [
        "Numbers = the execution order. Dashed frame = what the check runs; the grey panel = the steps repeated "
        "for every GUID. IDs shortened: 0000...a002 = 00000000-0000-0000-0000-00000000a002."])


# ---------------------------------------------------------------------------
# 10 Schedules per stage
# ---------------------------------------------------------------------------

def draw_schedules_per_stage():
    s = Svg(WIDTH, 900, "Schedules per stage: one switched-off file in git, a pair of values per stage")

    # Step 1: the file in git
    card(s, 30, 120, 300, 150, [
        "pl_daily_load.DataPipeline/", ".schedules in git", "daily at 02:00", "*enabled: false",
        "*enabledControlType: UserDisabled", "committed switched off"], kind="new", step=1, size=12)

    # Step 2: the git sync of DEV, drawn above the release frame
    s.arrow([(180, 120), (180, 78), (1050, 78), (1050, 118)],
            label="2. git sync of the DEV workspace: the committed pair, off", label_at=(615, 84))

    # Steps 3 and 4: the release, in each stage
    s.container(370, 100, 480, 390, "deploy.py --environment <stage> (step 11 of every stage)")
    card(s, 395, 140, 430, 140, [
        "Rule 1 in deploy/parameter.yml", "find \"enabled\":\\s*(true|false)", "only for pl_daily_load, **/.schedules",
        "the capture group becomes:", "DEV false, QA true, PROD false"], step=3, size=12)
    card(s, 395, 320, 430, 140, [
        "Rule 2, the same filters", "find \"enabledControlType\":\\s*\"(UserEnabled|UserDisabled)\"",
        "the capture group becomes:", "DEV UserDisabled, QA UserEnabled,", "PROD UserDisabled"], step=4, size=12)
    s.arrow([(330, 195), (393, 195)], label="its file", label_at=(361, 189))
    s.arrow([(610, 280), (610, 318)])

    # The result in each workspace
    results = [
        (120, ["pl_daily_load in DEV", "false + UserDisabled", "never runs; the release writes", "the same pair"]),
        (245, ["pl_daily_load in QA", "true + UserEnabled", "runs daily at 02:00"]),
        (370, ["pl_daily_load in PROD", "false + UserDisabled", "until it goes live there:", "one value per rule"]),
    ]
    for top, lines in results:
        card(s, 890, top, 320, 100, lines, kind="ok", size=12)
        s.arrow([(825, 390), (858, 390), (858, top + 50), (888, top + 50)])

    # Why two rules: the two fields always travel as a pair
    y = 540
    text_line(s, 30, y, "Why two rules: Fabric validates the two fields together", 13, 700, "#455a64")
    card(s, 30, y + 20, 360, 120, [
        "The pair Fabric validates", "enabled true goes with UserEnabled,", "enabled false goes with UserDisabled"],
         kind="existing", size=12)
    card(s, 440, y + 20, 360, 120, [
        "git holds a valid pair", "false + UserDisabled,", "so the DEV git sync is always valid"],
         kind="new", size=12)
    card(s, 850, y + 20, 360, 120, [
        "Rule 2 goes with rule 1", "every stage gets the control type", "that matches its enabled value"],
         kind="new", size=12)
    s.arrow([(390, y + 80), (438, y + 80)])
    s.arrow([(800, y + 80), (848, y + 80)])

    card(s, 30, y + 175, 1180, 74, [
        "tests/test_cicd_schedules.py with deploy/schedule_rules.py (PR 5, BUILD 1)",
        "applies both rules per stage as fabric-cicd applies a regex rule, and asserts DEV off, QA on, PROD off, every pair valid;",
        "a pair that does not match is reported with Fabric's message, before any sync or release"], kind="new", size=12)

    s.h = y + 270
    finish(s, "10_schedules_per_stage.svg", [
        "Numbers in dark circles = the execution order. Dashed frame = what deploy.py runs in each stage "
        "(DEV, then QA, then PROD).",
        "A find_replace rule changes every schedule of the file; one schedule out of several needs a "
        "key_value_replace rule (JSONPath) instead."])


if __name__ == "__main__":
    draw_release_flow()
    draw_pipeline_stages()
    draw_config_release()
    draw_data_model()
    draw_folder_map()
    draw_tests()
    draw_architecture()
    draw_parameter_binding()
    draw_hardcoded_id_check()
    draw_schedules_per_stage()
