"""Read a report in PBIR folder format: pages, visuals, bookmarks and the model it is bound to.

Standard library only. The folder layout read here:

    <report>.Report/definition.pbir                                  datasetReference.byPath -> the model folder
    <report>.Report/definition/pages/pages.json                      pageOrder = the page tabs, in order
    <report>.Report/definition/pages/<page>/page.json                displayName, visibility
    <report>.Report/definition/pages/<page>/visuals/<v>/visual.json  one visual
    <report>.Report/definition/bookmarks/bookmarks.json              the bookmark list
    <report>.Report/definition/bookmarks/<name>.bookmark.json        one bookmark, with the page it opens

    report = read_report("fabric/rep_plant_output.Report")
    [page["name"] for page in report["pages"]] -> ["home", "output_overview", ...]
"""

import json
import os
from pathlib import Path

FIELD_KINDS = ("Column", "Measure", "HierarchyLevel")
HIDDEN = "HiddenInViewMode"


def load_json(path):
    """The parsed JSON file, or None when it is missing or broken."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def literal_text(prop):
    """The text of a PBIR literal property, quotes removed.

    Example: literal_text({"expr": {"Literal": {"Value": "'home'"}}}) -> "home"
    """
    value = str(prop.get("expr", {}).get("Literal", {}).get("Value", ""))
    if len(value) >= 2 and value[0] == "'" and value[-1] == "'":
        return value[1:-1]
    return value


# ----------------------------------------------------------------- pages and visuals

def tab_order(visual):
    """Where a visual sits in the page's tab order (keyboard order), then its name.

    Example: tab_order({"name": "slc_year", "json": {"position": {"tabOrder": 1}}}) -> (1, "slc_year")
    """
    return (visual["json"].get("position", {}).get("tabOrder", 0), visual["name"])


def read_visuals(page_dir):
    """The visuals of one page folder in tab order: {"name", "type", "path", "json"}."""
    visuals = []
    for path in sorted((page_dir / "visuals").glob("*/visual.json")):
        data = load_json(path) or {}
        visuals.append({"name": data.get("name", path.parent.name),
                        "type": data.get("visual", {}).get("visualType", ""),
                        "path": path, "json": data})
    return sorted(visuals, key=tab_order)


def read_pages(definition_dir, page_order):
    """Every page folder, tabs first in pageOrder, then folders the order does not list."""
    pages_dir = definition_dir / "pages"
    folders = sorted(p.name for p in pages_dir.iterdir() if p.is_dir())
    ordered = [name for name in page_order if name in folders] + [name for name in folders if name not in page_order]
    pages = []
    for name in ordered:
        meta = load_json(pages_dir / name / "page.json") or {}
        pages.append({"name": name, "display_name": meta.get("displayName", name),
                      "hidden": meta.get("visibility") == HIDDEN, "in_tabs": name in page_order,
                      "visuals": read_visuals(pages_dir / name)})
    return pages


# ----------------------------------------------------------------- bookmarks

def read_bookmarks(definition_dir):
    """({bookmark name: page it opens}, names listed in bookmarks.json)."""
    folder = definition_dir / "bookmarks"
    listed = [item.get("name") for item in (load_json(folder / "bookmarks.json") or {}).get("items", [])]
    targets = {}
    for path in sorted(folder.glob("*.bookmark.json")):
        data = load_json(path) or {}
        targets[data.get("name", path.name.split(".")[0])] = data.get("explorationState", {}).get("activeSection", "")
    return targets, listed


def read_report(report_dir):
    """Everything the front-end test needs from one PBIR report folder."""
    report_dir = Path(report_dir)
    definition = report_dir / "definition"
    pbir = load_json(report_dir / "definition.pbir") or {}
    model_path = pbir.get("datasetReference", {}).get("byPath", {}).get("path", "")
    page_order = (load_json(definition / "pages" / "pages.json") or {}).get("pageOrder", [])
    bookmarks, listed = read_bookmarks(definition)
    # "../" parts are folded away, so a long path still fits the Windows path limit
    model_dir = Path(os.path.normpath(str(report_dir / model_path))) if model_path else None
    return {"name": report_dir.name, "model_dir": model_dir,
            "page_order": page_order, "pages": read_pages(definition, page_order),
            "bookmarks": bookmarks, "bookmarks_listed": listed}


# ----------------------------------------------------------------- fields inside a visual

def describe_field(kind, body):
    """(table, kind, name) of one field reference, or None when it has no table.

    Example: describe_field("Measure", {"Expression": {"SourceRef": {"Entity": "f"}}, "Property": "Qty"}) -> ("f", "Measure", "Qty")
             a HierarchyLevel gives ("dim_date", "HierarchyLevel", "Calendar.Year")
    """
    if kind == "HierarchyLevel":
        hierarchy = body.get("Expression", {}).get("Hierarchy", {})
        table = hierarchy.get("Expression", {}).get("SourceRef", {}).get("Entity")
        name = "%s.%s" % (hierarchy.get("Hierarchy"), body.get("Level"))
    else:
        table = body.get("Expression", {}).get("SourceRef", {}).get("Entity")
        name = body.get("Property")
    if not table:
        return None  # a reference through a query alias ("Source"), not a model table
    return (table, kind, name)


def field_refs(node):
    """Every field a visual uses, anywhere in its JSON: projections, sorts, filters, saved levels.

    Example: field_refs({"field": {"Column": {"Expression": {"SourceRef": {"Entity": "dim_plant"}}, "Property": "plant"}}})
             -> [("dim_plant", "Column", "plant")]
    """
    found = []
    if isinstance(node, dict):
        for key, value in node.items():
            if key in FIELD_KINDS and isinstance(value, dict):
                ref = describe_field(key, value)
                if ref:
                    found.append(ref)
                continue
            found.extend(field_refs(value))
    elif isinstance(node, list):
        for item in node:
            found.extend(field_refs(item))
    return found


def projections(visual, role):
    """The projections of one role (Rows, Values, Category ...) of a visual's query."""
    state = visual["json"].get("visual", {}).get("query", {}).get("queryState", {})
    return state.get(role, {}).get("projections", [])


def projection_field(projection):
    """(table, kind, name) of the one field of a projection."""
    refs = field_refs(projection.get("field", {}))
    return refs[0] if refs else None


def saved_row_levels(visual):
    """The saved expansion levels of a matrix's rows, in order (empty when nothing is saved)."""
    for state in visual["json"].get("visual", {}).get("expansionStates", []):
        if "Rows" in state.get("roles", []):
            return state.get("levels", [])
    return []


def button_link(visual):
    """(link type, target) of an action button: ("PageNavigation", page) or ("Bookmark", bookmark).

    Example: a button with type 'PageNavigation' and navigationSection 'home' -> ("PageNavigation", "home")
    Returns (None, None) for a visual that is not a button or has no link.
    """
    if visual["type"] != "actionButton":
        return None, None
    links = visual["json"].get("visual", {}).get("visualContainerObjects", {}).get("visualLink", [])
    if not links:
        return None, None
    props = links[0].get("properties", {})
    link_type = literal_text(props.get("type", {}))
    if link_type == "PageNavigation":
        return link_type, literal_text(props.get("navigationSection", {}))
    if link_type == "Bookmark":
        return link_type, literal_text(props.get("bookmark", {}))
    return link_type, None
