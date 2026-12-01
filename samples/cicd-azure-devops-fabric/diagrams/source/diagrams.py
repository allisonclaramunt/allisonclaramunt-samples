"""Draw the diagrams of the CI/CD sample as SVG files.

Run from the repository root:
    python samples/cicd-azure-devops-fabric/diagrams/source/diagrams.py
    python tools/diagrams/render_png.py samples/cicd-azure-devops-fabric/diagrams/*.svg

Writes, next to this folder:
    01_release_flow.svg      one commit from a feature branch to PROD
    02_pipeline_stages.svg   the steps of cd-release.yml, per stage, with the failure paths
    03_config_release.svg    the release of the configuration database inside each stage

Colours, rules and checklist: tools/diagrams/README.md.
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
    s.h = y - 6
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


if __name__ == "__main__":
    draw_release_flow()
    draw_pipeline_stages()
    draw_config_release()
