"""Front-end test of a PBIR report against its TMDL model: static checks first, then the click-through test plan.

Usage (from the project folder):
    python checks/front_end_test.py fabric/rep_plant_output.Report
    python checks/front_end_test.py fabric/rep_plant_output.Report --plan test_plan.csv

The model is found through definition.pbir (datasetReference.byPath); --model overrides it.

Static checks (each finding names the page and the visual):
- field:       every field a visual uses exists in the model, as a column, measure or hierarchy level of that table;
- matrix:      every matrix has rows and values bound;
- level_key:   every saved expansion level of a matrix is keyed to the row field at its position
               (a level without a key, or keyed to another column, fails with "Error fetching data" when a row is opened);
- button:      every page button opens an existing page, every bookmark button applies an existing bookmark;
- bookmark:    every bookmark opens an existing page, and bookmarks.json lists exactly the bookmark files;
- tab:         the page tabs (pageOrder) match the page folders, and no tab is an empty page.

The test plan lists what a person still clicks in the report editor: every tab, every button, every matrix level,
every slicer alone and with several values, every pair of slicers on a page, and all slicers of a page together.

Exit code 1 when any check fails, 2 when the model cannot be found. Standard library only.
"""

import argparse
import csv
import sys
from collections import Counter, OrderedDict
from itertools import combinations
from pathlib import Path

from pbir_report import (button_link, field_refs, projection_field, projections, read_report,
                         saved_row_levels)
from tmdl_model import read_model

CHECKS = ("field", "matrix", "level_key", "button", "bookmark", "tab")
PLAN_KINDS = ("tab", "button", "matrix_level", "slicer_alone", "slicer_several", "slicer_pair", "slicers_all")
MATRIX = "pivotTable"
SLICER = "slicer"
KIND_WORDS = {"Column": "column", "Measure": "measure", "HierarchyLevel": "hierarchy level"}


def finding(check, page, visual, message):
    """One finding. Example: finding("tab", "page_1", "", "the tab is an empty page")."""
    return {"check": check, "page": page, "visual": visual, "message": message}


def visuals_of(report):
    """(page name, visual) for every visual of the report, pages in tab order."""
    for page in report["pages"]:
        for visual in page["visuals"]:
            yield page["name"], visual


def field_text(ref):
    """A field as people read it. Example: ("fact_production", "Measure", "Scrap %") -> "fact_production[Scrap %]"."""
    table, _, name = ref
    return "%s[%s]" % (table, name)


# ----------------------------------------------------------------- check: field

def field_exists(ref, model):
    """True when the model holds this column, measure or hierarchy level in this table.

    Example: field_exists(("dim_date", "HierarchyLevel", "Calendar.Week"), model) -> True
    """
    table, kind, name = ref
    if table not in model:
        return False
    if kind == "Column":
        return name in model[table]["columns"]
    if kind == "Measure":
        return name in model[table]["measures"]
    hierarchy, _, level = name.partition(".")
    return level in model[table]["hierarchies"].get(hierarchy, {})


def check_fields(report, model):
    """Fields used by a visual that the model does not hold, once per visual and field."""
    findings = []
    for page, visual in visuals_of(report):
        seen = []
        for ref in field_refs(visual["json"]):
            if ref in seen:
                continue
            seen.append(ref)
            if not field_exists(ref, model):
                message = "%s %s is not in the model" % (KIND_WORDS[ref[1]], field_text(ref))
                findings.append(finding("field", page, visual["name"], message))
    return findings


# ----------------------------------------------------------------- check: matrix

def check_matrices(report):
    """Matrices with no row field or no value bound: they show nothing, or one meaningless total."""
    findings = []
    for page, visual in visuals_of(report):
        if visual["type"] != MATRIX:
            continue
        for role in ("Rows", "Values"):
            if not projections(visual, role):
                findings.append(finding("matrix", page, visual["name"], "the matrix has no %s bound" % role))
    return findings


# ----------------------------------------------------------------- check: level_key

def key_column_for(row_ref, model):
    """(table, column) a saved level of this row field must be keyed to.

    A column row is keyed to itself; a hierarchy level row to the column behind that level in the model.
    Example: key_column_for(("dim_date", "HierarchyLevel", "Calendar.Month"), model) -> ("dim_date", "month_name")
    """
    table, kind, name = row_ref
    if kind != "HierarchyLevel":
        return (table, name)
    hierarchy, _, level = name.partition(".")
    return (table, model.get(table, {}).get("hierarchies", {}).get(hierarchy, {}).get(level))


def level_key_problem(number, row_ref, level, model):
    """The problem of one saved level, or None. Levels are matched to row fields by position, as the editor does."""
    if row_ref is None:
        return "saved level %d has no row field at its position" % number
    keys = field_refs(level.get("identityKeys", []))
    if not keys:
        return "saved level %d (%s) has no identity key: opening a row fails" % (number, field_text(row_ref))
    expected = key_column_for(row_ref, model)
    actual = (keys[0][0], keys[0][2])
    if actual != expected:
        return "saved level %d (%s) is keyed to %s[%s], expected %s[%s]" % (
            number, field_text(row_ref), actual[0], actual[1], expected[0], expected[1])
    return None


def check_saved_levels(report, model):
    """Saved expansion levels of every matrix, each keyed to the row field at its own position."""
    findings = []
    for page, visual in visuals_of(report):
        if visual["type"] != MATRIX:
            continue
        rows = [projection_field(p) for p in projections(visual, "Rows")]
        for index, level in enumerate(saved_row_levels(visual)):
            row_ref = rows[index] if index < len(rows) else None
            problem = level_key_problem(index + 1, row_ref, level, model)
            if problem:
                findings.append(finding("level_key", page, visual["name"], problem))
    return findings


# ----------------------------------------------------------------- check: button

def check_buttons(report):
    """Buttons that open a page or apply a bookmark the report does not have."""
    page_names = {page["name"] for page in report["pages"]}
    findings = []
    for page, visual in visuals_of(report):
        link_type, target = button_link(visual)
        if link_type == "PageNavigation" and target not in page_names:
            findings.append(finding("button", page, visual["name"], "opens page '%s', which does not exist" % target))
        if link_type == "Bookmark" and target not in report["bookmarks"]:
            findings.append(finding("button", page, visual["name"], "applies bookmark '%s', which does not exist" % target))
    return findings


# ----------------------------------------------------------------- check: bookmark

def check_bookmarks(report):
    """Bookmarks that open a missing page, and differences between bookmarks.json and the bookmark files."""
    page_names = {page["name"] for page in report["pages"]}
    findings = []
    for name, target in sorted(report["bookmarks"].items()):
        if target not in page_names:
            findings.append(finding("bookmark", "", name, "opens page '%s', which does not exist" % target))
        if name not in report["bookmarks_listed"]:
            findings.append(finding("bookmark", "", name, "has a file but is not listed in bookmarks.json"))
    for name in report["bookmarks_listed"]:
        if name not in report["bookmarks"]:
            findings.append(finding("bookmark", "", name, "is listed in bookmarks.json but has no file"))
    return findings


# ----------------------------------------------------------------- check: tab

def check_tabs(report):
    """Tabs without a page folder, page folders without a tab, and visible tabs with no visual on them."""
    folders = {page["name"] for page in report["pages"]}
    findings = []
    for name in report["page_order"]:
        if name not in folders:
            findings.append(finding("tab", name, "", "pages.json lists this tab but the page folder is missing"))
    for page in report["pages"]:
        if not page["in_tabs"]:
            findings.append(finding("tab", page["name"], "", "the page folder is not in pages.json"))
        elif not page["hidden"] and not page["visuals"]:
            findings.append(finding("tab", page["name"], "", "the tab '%s' is an empty page" % page["display_name"]))
    return findings


def run_checks(report, model):
    """Every static check, in the order of CHECKS."""
    return (check_fields(report, model) + check_matrices(report) + check_saved_levels(report, model)
            + check_buttons(report) + check_bookmarks(report) + check_tabs(report))


# ----------------------------------------------------------------- the test plan

def case(kind, page, item, action):
    """One test case of the plan. Example: case("tab", "home", "", "open the tab")."""
    return {"kind": kind, "page": page, "item": item, "action": action}


def tab_cases(report):
    """Open every visible tab."""
    return [case("tab", page["name"], "", "open the tab; every visual shows data or a clear empty state")
            for page in report["pages"] if page["in_tabs"] and not page["hidden"]]


def button_cases(report):
    """Click every button that has a target."""
    cases = []
    for page, visual in visuals_of(report):
        link_type, target = button_link(visual)
        if link_type == "PageNavigation":
            cases.append(case("button", page, visual["name"], "click: opens page '%s'" % target))
        elif link_type == "Bookmark":
            cases.append(case("button", page, visual["name"], "click: applies bookmark '%s'" % target))
    return cases


def matrix_level_cases(report):
    """Open one row of every matrix level that has a level below it (+ on the row, not 'expand all')."""
    cases = []
    for page, visual in visuals_of(report):
        if visual["type"] != MATRIX:
            continue
        rows = [projection_field(p) for p in projections(visual, "Rows")]
        for index in range(1, len(rows)):
            action = "open one %s row with +: its %s rows show data" % (field_text(rows[index - 1]), field_text(rows[index]))
            cases.append(case("matrix_level", page, visual["name"], action))
    return cases


def slicers_by_page(report):
    """{page: [slicer names]} for the pages that have slicers, in tab order."""
    found = OrderedDict()
    for page, visual in visuals_of(report):
        if visual["type"] == SLICER:
            found.setdefault(page, []).append(visual["name"])
    return found


def slicer_cases(report):
    """Every slicer alone and with several values, every pair on its page, and all slicers of a page together.

    A page with n slicers gives n + n + n*(n-1)/2 cases, plus one 'all together' case when n >= 3
    (with two slicers, all together is the pair).
    """
    cases = []
    for page, names in slicers_by_page(report).items():
        for name in names:
            cases.append(case("slicer_alone", page, name, "pick one value; every visual of the page follows"))
            cases.append(case("slicer_several", page, name, "pick several values; totals add up"))
        for first, second in combinations(names, 2):
            cases.append(case("slicer_pair", page, first + " + " + second, "one value in each; no visual goes blank"))
        if len(names) >= 3:
            cases.append(case("slicers_all", page, " + ".join(names), "one value in every slicer at once"))
    return cases


def build_test_plan(report):
    """The full click-through plan, in the order of PLAN_KINDS."""
    return tab_cases(report) + button_cases(report) + matrix_level_cases(report) + slicer_cases(report)


def count_cases(plan):
    """{kind: number of cases} for every kind of PLAN_KINDS, zeros included."""
    counts = Counter(item["kind"] for item in plan)
    return OrderedDict((kind, counts.get(kind, 0)) for kind in PLAN_KINDS)


def count_fields(report):
    """How many distinct model fields the report uses."""
    distinct = set()
    for _, visual in visuals_of(report):
        distinct.update(field_refs(visual["json"]))
    return len(distinct)


# ----------------------------------------------------------------- output

def format_findings(findings):
    """One line per finding, grouped by check. Example: "LEVEL_KEY  plan_vs_actual / matrix_plan: saved level 3 ..."."""
    lines = []
    for check in CHECKS:
        for item in findings:
            if item["check"] != check:
                continue
            where = " / ".join(part for part in (item["page"], item["visual"]) if part)
            lines.append("%-10s %s: %s" % (check.upper(), where, item["message"]))
    lines.append("Findings: %d" % len(findings))
    return lines


def format_plan_summary(report, plan):
    """The size of the test plan, one line per kind of case."""
    lines = ["Test plan for %s (%d fields used):" % (report["name"], count_fields(report))]
    for kind, number in count_cases(plan).items():
        lines.append("  %-15s %d" % (kind, number))
    lines.append("  %-15s %d" % ("total", len(plan)))
    return lines


def write_plan_csv(plan, path):
    """The test plan as a CSV checklist, with an empty 'result' column for the person who clicks."""
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["number", "kind", "page", "item", "action", "result"])
        for number, item in enumerate(plan, start=1):
            writer.writerow([number, item["kind"], item["page"], item["item"], item["action"], ""])


def main(argv=None):
    """Run the checks, print the findings and the plan size; return the exit code."""
    parser = argparse.ArgumentParser(description="Front-end test of a PBIR report against its TMDL model.")
    parser.add_argument("report", help="the <name>.Report folder")
    parser.add_argument("--model", help="the <name>.SemanticModel folder (default: definition.pbir byPath)")
    parser.add_argument("--plan", help="write the test plan to this CSV file")
    args = parser.parse_args(argv)
    report = read_report(args.report)
    # Step 1: find the model
    model_dir = Path(args.model) if args.model else report["model_dir"]
    if model_dir is None or not (Path(model_dir) / "definition" / "tables").is_dir():
        print("MODEL not found: %s" % model_dir)
        return 2
    # Step 2: the static checks
    findings = run_checks(report, read_model(model_dir))
    for line in format_findings(findings):
        print(line)
    # Step 3: the test plan
    plan = build_test_plan(report)
    for line in format_plan_summary(report, plan):
        print(line)
    if args.plan:
        write_plan_csv(plan, args.plan)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
