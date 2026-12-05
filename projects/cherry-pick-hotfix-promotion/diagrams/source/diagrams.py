"""Draw the diagrams of the hotfix promotion project as SVG files.

Run from the repository root:
    python projects/cherry-pick-hotfix-promotion/diagrams/source/diagrams.py
    python tools/diagrams/render_png.py projects/cherry-pick-hotfix-promotion/diagrams/*.svg

Writes, next to this folder:
    01_at_a_glance.svg        the hotfix from dev to the target stage, in execution order
    02_architecture.svg       what lives in git, in Azure DevOps and in Fabric
    03_pipeline_stages.svg    promote-hotfix.yml: stages, steps, approvals and failure paths
    04_control_files.svg      the files that steer a promotion, and their fields
    05_promote_decisions.svg  the checks build_promote_branch.py runs for every commit
    06_prerelease_check.svg   what the release would publish, and the in-development test by path
    07_compare_rules.svg      the before / after rules and the four planted faults
    08_folder_map.svg         every folder and file, and when a run uses it
    09_tests.svg              each test module and what it proves

Colours, rules and checklist: tools/diagrams/README.md.
"""
import sys
from html import escape
from pathlib import Path

# The toolkit lives in <repository root>/tools/diagrams (this file: projects/<name>/diagrams/source/)
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools" / "diagrams"))

import svgkit  # noqa: E402
from svgkit import FONT, STYLE, Svg  # noqa: E402

svgkit.LEGEND_NAMES["new"] = "Built in this project"

OUT_DIR = Path(__file__).resolve().parents[1]
WIDTH = 1240
RED = "#c62828"
NOTES_COLOR = "#37474f"


# ---------------------------------------------------------------------------
# Small helpers on top of svgkit
# ---------------------------------------------------------------------------

def text_width(text, size, bold):
    """Rough width of a text in pixels, a little generous on purpose."""
    return len(text) * size * (0.6 if bold else 0.55)


def check_fit(lines, width, height, size, name):
    """Print a warning when a text would leave its box."""
    for line in lines:
        bold = line.startswith("*")
        if text_width(line.lstrip("*"), size, bold) > width - 14:
            print("WARNING %s: line too wide: %s" % (name, line))
    if len(lines) * (size + 5) > height - 8:
        print("WARNING %s: too many lines for the height %s" % (name, height))


def card(s, x, y, w, h, lines, kind="new", step=None, person=False, size=12.5):
    """A box whose first line is bold; a line starting with '*' is bold too; optional step badge and person."""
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
        cx, cy = x + 24, y + h / 2
        s.parts.append(f'<circle cx="{cx}" cy="{cy - 9}" r="7" fill="#ffffff" stroke="{stroke}" stroke-width="1.8"/>')
        s.parts.append(f'<path d="M{cx - 12},{cy + 14} Q{cx - 12},{cy} {cx},{cy} Q{cx + 12},{cy} {cx + 12},{cy + 14} Z" '
                       f'fill="#ffffff" stroke="{stroke}" stroke-width="1.8"/>')
    if step is not None:
        badge(s, x, y, step)
    return (x, y, w, h)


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


def order_legend(s, y, text):
    """One line that explains the step numbers."""
    s.text(30, y, ["Execution order: " + text], size=12, anchor="start", color=NOTES_COLOR)


def finish(s, name, notes):
    """Write the notes line(s), the colour legend and the file."""
    y = s.h + 4
    for note in notes:
        s.text(30, y, [note], size=12, anchor="start", color=NOTES_COLOR)
        y += 18
    s.h = int(round(y - 6))
    s.save(str(OUT_DIR / name), auto_legend=True)
    print("wrote", OUT_DIR / name)


def table_diagram(name, title, col_widths, rows, notes, row_kinds=None, height=None):
    """A diagram that is one table, centred, with notes and legend."""
    total = sum(col_widths)
    probe = Svg(WIDTH, 2000, title)
    used = probe.table((WIDTH - total) / 2, 60, col_widths, rows, size=12, row_kinds=row_kinds)
    s = Svg(WIDTH, height or int(60 + used + 30), title)
    s.table((WIDTH - total) / 2, 60, col_widths, rows, size=12, row_kinds=row_kinds)
    finish(s, name, notes)


# ---------------------------------------------------------------------------
# 01 At a glance
# ---------------------------------------------------------------------------

def draw_at_a_glance():
    s = Svg(WIDTH, 640, "A hotfix by cherry-pick: only the fix travels, only one workspace is released")

    # Row 1: dev -> build the promote branch -> pre-release check -> review
    card(s, 35, 80, 270, 120, ["dev branch", "*orchestration change: stays", "*hotfix: picked",
                               "*draft (InDevelopment): stays", "nothing is merged from dev"], kind="existing")
    card(s, 365, 80, 250, 120, ["build_promote_branch.py", "new branch from qa, not dev", "cherry-pick -x of the hotfix",
                                "any file outside the scope:", "refused, nothing created"], step=1)
    card(s, 675, 80, 240, 120, ["prerelease_check.py", "lists what WOULD be published", "fails on in-development",
                                "items or files the release", "would not carry"], step=2)
    card(s, 975, 80, 230, 120, ["Reviewer", "*reads a one-commit", "pull request, merges", "without squash"],
         kind="actor", step=3, person=True)
    s.arrow([(305, 140), (363, 140)], label="hotfix only")
    s.arrow([(615, 140), (673, 140)])
    s.arrow([(915, 140), (973, 140)])

    # Row 2, right to left: qa -> scoped release -> data run -> compare
    card(s, 975, 270, 230, 100, ["qa branch", "the merge commit holds", "the hotfix and nothing else"],
         kind="existing", step=4)
    card(s, 675, 270, 240, 100, ["deploy_scoped.py", "after an approval: publishes", "ONE workspace folder"], step=5)
    card(s, 365, 270, 250, 100, ["Data run in QA", "the usual schedule runs", "the notebook with the fix"],
         kind="existing", step=6)
    card(s, 35, 270, 270, 100, ["compare_before_after.py", "totals before vs after;", "proven on planted faults first"],
         kind="ok", step=7)
    s.arrow([(1090, 200), (1090, 268)], label="merge")
    s.arrow([(975, 320), (917, 320)])
    s.arrow([(675, 320), (617, 320)])
    s.arrow([(365, 320), (307, 320)])

    # Row 3: the QA workspaces
    s.container(330, 420, 880, 160, "Fabric, QA stage: one workspace per folder of the branch", title_x=640)
    card(s, 350, 455, 270, 100, ["process workspace", "notebooks: republished;", "only the fixed one changes"],
         kind="ok")
    card(s, 645, 455, 270, 100, ["orchestrate workspace", "not touched: pipelines and", "their schedules stay as they are"],
         kind="existing")
    card(s, 940, 455, 250, 100, ["model workspace", "not touched: any fix made", "there by hand survives"],
         kind="existing")
    s.arrow([(795, 370), (795, 400), (485, 400), (485, 453)], label="only this folder", label_at=(640, 394))

    s.text(35, 450, ["What the hotfix", "does not need:"], size=12.5, anchor="start", color=NOTES_COLOR, bold_first=True)
    s.text(35, 492, ["a full merge dev -> qa,", "a release of every", "workspace, or a manual", "edit in QA"],
           size=12, anchor="start", color=NOTES_COLOR)
    order_legend(s, 616, "1 to 4 build, check, review and merge the promote branch; 5 to 7 release, run and compare.")
    finish(s, "01_at_a_glance.svg", ["PROD follows the same path from the prod branch, once QA is confirmed."])


# ---------------------------------------------------------------------------
# 02 Architecture
# ---------------------------------------------------------------------------

def draw_architecture():
    s = Svg(WIDTH, 560, "Architecture: what lives in git, in Azure DevOps and in Fabric")

    s.container(30, 60, 360, 440, "Git repository")
    card(s, 50, 95, 320, 70, ["dev", "development; every change lands here first"], kind="existing")
    card(s, 50, 185, 320, 90, ["promote/<change>-to-qa", "built from qa by the pipeline:", "the hotfix commits only"])
    card(s, 50, 295, 320, 70, ["qa, prod", "one branch per stage; branch policy:", ], kind="existing")
    s.text(210, 357, ["one reviewer, no squash merge"], size=12, color="#263238")
    card(s, 50, 385, 320, 95, ["Files of this project", "hotfix_request.yml, release_scope.yml,", "compare_rules.yml,",
                               "one parameter.yml per workspace folder"])

    s.container(440, 60, 360, 440, "Azure DevOps")
    card(s, 460, 95, 320, 90, ["promote-hotfix.yml", "started by hand with stage, change", "and commit ids"])
    card(s, 460, 205, 320, 90, ["Environments with approvals", "<stage>-hotfix-release", "<stage>-hotfix-verify"],
         kind="existing")
    card(s, 460, 315, 320, 75, ["Pull request into qa / prod", "opened and reviewed by people"], kind="actor")
    card(s, 460, 410, 320, 70, ["Variable group (Key Vault)", "service principal of the release"], kind="existing")

    s.container(850, 60, 360, 440, "Microsoft Fabric, per stage")
    card(s, 870, 95, 320, 80, ["process workspace", "the only one a hotfix release publishes"], kind="ok")
    card(s, 870, 195, 320, 80, ["orchestrate workspace", "pipelines and schedules: not touched"], kind="existing")
    card(s, 870, 295, 320, 80, ["model workspace", "semantic models: not touched"], kind="existing")
    s.db(870, 395, 320, 85, ["lh_gold", "the Gold fact; totals read before and after"], kind="existing")

    s.arrow([(460, 160), (415, 160), (415, 230), (372, 230)])
    s.arrow([(460, 352), (372, 330)], label="merge", label_at=(416, 333))
    s.arrow([(780, 137), (868, 137)])
    finish(s, "02_architecture.svg", ["Arrows: the pipeline builds the promote branch and releases the process workspace; "
                                      "people merge the pull request.",
                                      "The pipeline never writes to qa or prod itself. Only a reviewed pull request does."])


# ---------------------------------------------------------------------------
# 03 Pipeline stages
# ---------------------------------------------------------------------------

def draw_pipeline_stages():
    s = Svg(WIDTH, 760, "promote-hotfix.yml: three stages, two approvals, and where a run stops")

    s.container(30, 60, 1180, 150, "PREPARE (runs at once)")
    card(s, 55, 100, 260, 90, ["Local branches", "dev and the target, from", "origin (full history)"], step=1)
    card(s, 345, 100, 260, 90, ["Build the promote branch", "cherry-pick -x, scope check,", "pull request text"], step=2)
    card(s, 635, 100, 260, 90, ["Pre-release check", "on the promote branch,", "against the target"], step=3)
    card(s, 925, 100, 260, 90, ["Push the branch", "promote/* only, never", "a force push"], step=4)
    for x in (315, 605, 895):
        s.arrow([(x, 145), (x + 28, 145)])

    card(s, 450, 230, 340, 80, ["People", "*open the pull request,", "*review it and merge it"], kind="actor", person=True)
    s.arrow([(1055, 190), (1055, 270), (792, 270)])

    s.container(30, 330, 1180, 175, "RELEASE (after the approval of <stage>-hotfix-release)", title_x=400)
    card(s, 55, 370, 210, 110, ["Merged?", "the promote branch", "must be in the", "target's history"], step=5)
    card(s, 285, 370, 210, 110, ["Target items", "the live item list", "of the workspace", "(Fabric REST API)"], step=6)
    card(s, 515, 370, 210, 110, ["Pre-release check", "on the merged commit,", "with the item list:", "no deletions"], step=7)
    card(s, 745, 370, 210, 110, ["Totals before", "Gold totals saved", "as an artifact"], step=8)
    card(s, 975, 370, 210, 110, ["Scoped release", "deploy_scoped.py:", "ONE workspace", "folder"], step=9)
    for x in (265, 495, 725, 955):
        s.arrow([(x, 425), (x + 18, 425)])
    s.arrow([(620, 305), (620, 328), (160, 328), (160, 368)])

    s.container(30, 530, 760, 150, "VERIFY (after the approval of <stage>-hotfix-verify: the data run has finished)",
                title_x=260)
    card(s, 55, 570, 330, 90, ["Self-test of the comparison", "the four planted faults", "must all be found"], step=10)
    card(s, 425, 570, 340, 90, ["Totals after and compare", "the fix arrived; nothing else", "moved"], kind="ok", step=11)
    s.arrow([(385, 615), (423, 615)])
    s.arrow([(1080, 480), (1080, 515), (220, 515), (220, 568)])

    card(s, 840, 570, 370, 90, ["The run stops", "a refused commit, a failed check or", "an unmerged branch: nothing is published"],
         kind="error")
    red_arrow(s, [(765, 190), (765, 222), (1190, 222), (1190, 568)], label="steps 2, 3 fail", label_at=(1120, 216))
    red_arrow(s, [(160, 480), (160, 500), (870, 500), (870, 568)], label="steps 5, 7 fail", label_at=(560, 494))
    order_legend(s, 712, "1 to 4 at once; the review by people; 5 to 9 after the first approval; 10 and 11 after the second.")
    finish(s, "03_pipeline_stages.svg", ["An approval waits for the timeout set on its environment (up to 30 days); "
                                         "if it expires, the run ends and nothing more happens."])


# ---------------------------------------------------------------------------
# 04 Control files
# ---------------------------------------------------------------------------

def draw_control_files():
    rows = [
        ["File", "Field", "What it controls", "Example"],
        ["promote/hotfix_request.yml", "change", "name of the promote branch", "fix-material-cost"],
        ["", "source_branch", "where the commits come from", "dev"],
        ["", "commits", "the hotfix commits (any order)", "[<commit-id>]"],
        ["", "allowed_paths", "the only folders / files they may touch", "[fabric/process/nb_transform_...]"],
        ["release/release_scope.yml", "workspace_folder", "the ONE folder released (repository_directory)", "process"],
        ["(one block per stage)", "folder_exclude_regex", "fabric-cicd folder_path_exclude_regex", "^/InDevelopment(?:/|$)"],
        ["", "items_to_include", "optional: named items only", "[] = the whole folder"],
        ["", "unpublish_orphans", "delete items that are not in git", "false for a hotfix"],
        ["", "in_development_folders", "never published; tested by path", "[InDevelopment]"],
        ["", "required_release_files", "release stops if one is missing", "3 files"],
        ["checks/compare_rules.yml", "fixed_column, fixed_where", "the value the hotfix corrects, and where", "material_cost, SYS_B"],
        ["", "follows_fixed", "columns that move by exactly its change", "[material_margin]"],
        ["", "unchanged_when_fixed", "columns that must not move", "[row_count, net_sales, ...]"],
        ["data/*_totals.csv", "one row per key", "Gold totals before, after, reference", "SYS_A / SYS_B x year x currency"],
    ]
    kinds = ["new"] * 4 + ["new"] * 6 + ["new"] * 3 + ["changed"]
    table_diagram("04_control_files.svg", "The files that steer a promotion, field by field",
                  [230, 200, 330, 280], rows,
                  ["Green: written once and reviewed in the pull request. Orange: written on every run."],
                  row_kinds=kinds)


# ---------------------------------------------------------------------------
# 05 Promote decisions
# ---------------------------------------------------------------------------

def draw_promote_decisions():
    s = Svg(WIDTH, 700, "build_promote_branch.py: every commit is checked before any branch exists")
    questions = [
        ("Is it a commit", "of this repository?"),
        ("Is it on the", "source branch?"),
        ("A plain commit,", "not a merge?"),
        ("Not in the target", "yet, in any form?"),
        ("Every file inside", "the allowed scope?"),
    ]
    refusals = ["unknown id", "written elsewhere", "list its commits", "already promoted", "outside the scope"]
    y = 115
    for n, (q, refusal) in enumerate(zip(questions, refusals)):
        cx = 140 + n * 230
        s.decision(cx, y, 190, 90, list(q), size=12)
        if n < 4:
            s.arrow([(cx + 95, y), (cx + 133, y)], label="yes", label_at=(cx + 114, y - 2))
        red_arrow(s, [(cx, y + 45), (cx, 213)], label="no", label_at=(cx + 6, 195), label_anchor="start")
        card(s, cx - 95, 215, 190, 55, ["Refused", refusal], kind="error", size=12)
    s.text(620, 294, ["All commits are checked first and every reason is reported at once; nothing exists yet."],
           size=12.5, color=NOTES_COLOR)

    card(s, 60, 340, 300, 95, ["Create the promote branch", "promote/<change>-to-<target>", "from the TARGET branch"], step=1)
    card(s, 470, 340, 300, 95, ["Cherry-pick -x", "oldest first, as on dev;", "each copy names its original"], step=2)
    card(s, 880, 340, 300, 95, ["Check the result", "exactly the listed commits;", "every changed file in scope"], step=3)
    s.arrow([(1155, 115), (1205, 115), (1205, 314), (210, 314), (210, 338)], label="yes", label_at=(1209, 200),
            label_anchor="start")
    s.arrow([(360, 387), (468, 387)])
    s.arrow([(770, 387), (878, 387)])

    card(s, 470, 495, 300, 95, ["Roll back", "abort the cherry-pick, delete the", "branch, restore the checkout"], kind="error", step=4)
    red_arrow(s, [(620, 435), (620, 493)], label="conflict", label_at=(628, 468), label_anchor="start")
    red_arrow(s, [(1030, 435), (1030, 542), (772, 542)], label="not exact", label_at=(1038, 490), label_anchor="start")
    card(s, 880, 600, 300, 60, ["Promote branch ready", "push and pull request text (optional)"], kind="ok", step=5)
    s.arrow([(1130, 435), (1130, 598)], label="exact", label_at=(1138, 520), label_anchor="start")
    order_legend(s, 640, "the five questions per commit, then 1 to 3; 4 only on a failure; 5 at the end.")
    finish(s, "05_promote_decisions.svg", ["\"Not in the target in any form\" also catches a hotfix promoted "
                                           "earlier under another commit id (git cherry)."])


# ---------------------------------------------------------------------------
# 06 Pre-release check
# ---------------------------------------------------------------------------

def draw_prerelease_check():
    s = Svg(WIDTH, 640, "prerelease_check.py: what WOULD be published, tested two independent ways")

    steps = [
        (["Items of the folder", "every .platform under", "fabric/<workspace_folder>"], "existing"),
        (["Item type in scope?", "item_types_in_scope"], "new"),
        (["Named item?", "items_to_include (if set)"], "new"),
        (["Name excluded?", "item_exclude_regex"], "new"),
        (["Folder excluded?", "folder_exclude_regex on", "the path with a leading /"], "new"),
    ]
    for n, (lines, kind) in enumerate(steps):
        x = 35 + n * 240
        card(s, x, 80, 210, 95, lines, kind=kind, step=n + 1)
        if n < 4:
            s.arrow([(x + 210, 127), (x + 238, 127)])
    card(s, 515, 230, 330, 80, ["WOULD PUBLISH", "the list printed before anything runs"], kind="ok")
    s.arrow([(1100, 175), (1100, 270), (847, 270)], label="kept", label_at=(1108, 225), label_anchor="start")
    card(s, 35, 230, 330, 80, ["LEFT OUT", "printed with the reason of each item"], kind="existing")
    s.arrow([(380, 175), (380, 205), (200, 205), (200, 228)], label="filtered", label_at=(290, 199))

    s.decision(680, 395, 330, 100, ["In an in-development folder?", "tested by PATH, not by pattern"], size=12)
    s.arrow([(680, 310), (680, 343)], label="each item", label_at=(688, 330), label_anchor="start")
    card(s, 980, 360, 230, 70, ["FAIL", "the pattern missed it"], kind="error")
    red_arrow(s, [(845, 395), (978, 395)], label="yes", label_at=(910, 389))
    card(s, 520, 480, 320, 70, ["Other rules", "hotfix files carried, no deletions,", ], kind="new", step=6)
    s.text(680, 542, ["release files present"], size=12.5, color=STYLE["new"][2])
    s.arrow([(680, 445), (680, 478)], label="no", label_at=(688, 466), label_anchor="start")

    rows = [["Folder pattern", "\"/InDevelopment\""],
            ["^InDevelopment/", "no match: published"],
            ["^/InDevelopment(?:/|$)", "match: left out"]]
    s.table(35, 360, [190, 170], rows, size=12, row_kinds=["error", "ok"])
    s.text(35, 484, ["Why two tests: a pattern written", "without the leading slash matches", "nothing, and every draft would go.",
                     "The path test catches it here."], size=12, anchor="start", color=NOTES_COLOR)
    order_legend(s, 600, "1 to 5 are the filters fabric-cicd applies, in its order; then the path test per item; then 6.")
    finish(s, "06_prerelease_check.svg", [])


# ---------------------------------------------------------------------------
# 07 Compare rules
# ---------------------------------------------------------------------------

def draw_compare_rules():
    s = Svg(WIDTH, 620, "compare_before_after.py: the rules, and the four faults it must find first")
    rules = [["#", "Rule (closed periods; the open one is only shown)", "Catches"],
             ["1", "every key of 'before' is still there", "a lost system, year or currency"],
             ["2", "what the fix must not touch did not move", "side effects, lost rows"],
             ["3", "the corrected value changed, with the right sign", "a release that never ran"],
             ["4", "columns built on it move by exactly its change", "margins out of step"],
             ["5", "equal to the reference run (DEV), within 0.1 %", "a fix that is only half right"]]
    s.table(35, 60, [40, 380, 260], rules, size=12, row_kinds=["new"] * 5)
    faults = [["Planted fault (self-test)", "Found by"],
              ["not deployed: corrected rows as before", "rule 3"],
              ["an untouched SAP system changed", "rule 2"],
              ["the fix too small, margins consistent", "rule 5"],
              ["rows lost in one corrected period", "rule 2"]]
    s.table(760, 60, [290, 155], faults, size=12, row_kinds=["error"] * 4)
    s.text(760, 250, ["The self-test passes only if the clean", "comparison has 0 FAIL and all four", "faults are found."],
           size=12.5, anchor="start", color=NOTES_COLOR)

    card(s, 35, 330, 250, 90, ["before_totals.csv", "saved before the release"], kind="changed", step=1)
    card(s, 35, 440, 250, 80, ["after_totals.csv", "after the first data run"], kind="changed", step=2)
    card(s, 360, 380, 300, 100, ["compare_before_after.py", "rules 1 to 5 per key", "(compare_rules.yml)"], step=3)
    card(s, 735, 330, 230, 80, ["0 FAIL", "the hotfix is confirmed"], kind="ok")
    card(s, 735, 440, 230, 80, ["FAIL lines", "key, rule and values"], kind="error")
    card(s, 360, 525, 300, 60, ["reference_totals.csv", "the same fix, DEV run"], kind="existing")
    s.arrow([(285, 375), (358, 415)])
    s.arrow([(285, 480), (358, 450)])
    s.arrow([(660, 410), (733, 375)])
    red_arrow(s, [(660, 450), (733, 478)])
    s.arrow([(510, 525), (510, 482)], label="optional", label_at=(518, 508), label_anchor="start")
    finish(s, "07_compare_rules.svg", ["Execution order: 1 before the release, 2 after the data run, 3 compares; "
                                       "the self-test runs first in the pipeline."])


# ---------------------------------------------------------------------------
# 08 Folder map and 09 Tests
# ---------------------------------------------------------------------------

def draw_folder_map():
    rows = [
        ["Folder / file", "What it holds", "Used in"],
        ["promote/build_promote_branch.py", "promote branch from the target + cherry-pick -x of the listed commits", "PREPARE, step 2"],
        ["promote/hotfix_request.yml", "change, source branch, commits, allowed paths", "PREPARE, step 2"],
        ["release/release_scope.yml", "per stage: the one workspace folder and the fabric-cicd filters", "steps 3, 6, 7, 9"],
        ["release/release_scope.py", "reads the scope; turns it into fabric-cicd arguments", "steps 3, 6, 7, 9"],
        ["release/prerelease_check.py", "what would be published / left out / deleted; FAIL rules", "steps 3 and 7"],
        ["release/deploy_scoped.py", "FabricWorkspace + publish_all_items for one folder", "RELEASE, step 9"],
        ["checks/compare_before_after.py", "before / after rules, --self-test with planted faults", "VERIFY, steps 10-11"],
        ["checks/compare_rules.yml", "which column the hotfix corrects, and where", "VERIFY"],
        ["shared/", "simple_yaml.py (settings reader), git_tools.py (git wrappers)", "all scripts"],
        ["fabric/process/", "two notebooks, InDevelopment/ drafts, parameter.yml", "the released folder"],
        ["fabric/orchestrate/", "the pipeline that runs the notebooks, parameter.yml", "never in a hotfix release"],
        ["pipelines/promote-hotfix.yml", "PREPARE, RELEASE, VERIFY with two approvals", "Azure DevOps"],
        ["sql/totals_snapshot.sql", "Gold totals per SAP system, year and currency", "steps 8 and 11"],
        ["data/", "fictitious totals before / after / reference, a workspace item list", "tests, self-test"],
        ["tests/", "pytest with real git in a temp folder", "locally"],
    ]
    table_diagram("08_folder_map.svg", "Folder map: every file, and the step of the run that uses it",
                  [270, 520, 230], rows, [])


def draw_tests():
    rows = [
        ["Test module", "What it proves", "Data"],
        ["test_promote_branch.py", ["only the hotfix travels; scope, merge, duplicate, unknown and",
                                    "stray commits refused; a conflict leaves nothing behind;", "push to a bare remote"],
         "a real git repository in a temp folder"],
        ["test_prerelease_check.py", ["the publish list; a folder pattern that matches nothing is",
                                      "caught; hotfix files outside the scope; deletions; release files",
                                      "missing on the production branch"], "this project's fabric/ and a temp repository"],
        ["test_release_scope_and_deploy.py", ["the scope becomes exactly these fabric-cicd calls; no deletion",
                                              "unless asked; secrets never in a message"], "a fake fabric-cicd module"],
        ["test_compare_before_after.py", ["clean data: 0 FAIL; each planted fault found by its own rule;",
                                          "why the reference run matters"], "data/*_totals.csv"],
        ["test_hotfix_notebook_and_files.py", ["the notebook finds SAP fields by code; the pipeline has its gates;",
                                               "every diagram of the README exists"], "the notebook, yml, README"],
    ]
    table_diagram("09_tests.svg", "Tests: each module and what it proves", [260, 470, 290], rows,
                  ["No Spark, no Fabric, no network: pure Python and the git command line."])


if __name__ == "__main__":
    draw_at_a_glance()
    draw_architecture()
    draw_pipeline_stages()
    draw_control_files()
    draw_promote_decisions()
    draw_prerelease_check()
    draw_compare_rules()
    draw_folder_map()
    draw_tests()
