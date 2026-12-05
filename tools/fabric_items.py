"""Local checks that Fabric items in git format are well formed and would import through git sync.

Each check returns a list of problems (strings); an empty list means the item passed.
The rules follow the Fabric git format as used in real workspaces:
- every item: .platform (platformProperties 2.0.0), type matching the folder suffix, unique GUID logicalId;
- Notebook: "# Fabric notebook source" header, CELL / MARKDOWN / PARAMETERS CELL blocks, valid META JSON,
  markdown lines start with "# " (an empty line is "# " with the space), code compiles;
- DataPipeline: properties.activities, unique names, dependsOn targets exist, Fabric activity types only,
  notebook and child-pipeline references point to items in the repo;
- SemanticModel: definition.pbism, database.tmdl with compatibilityLevel, model.tmdl, tables, relationships
  pointing to existing columns, no calculated columns;
- Report (PBIR): definition.pbir pointing to an existing model, version.json, report.json, pages.json pageOrder
  matching the page folders, every page and visual JSON parses.

Example:
    for item in find_items(Path("projects")):
        print(item.name, check_item(item, all_items))
"""

import json
import re
from pathlib import Path

PLATFORM_SCHEMA = "gitIntegration/platformProperties/2.0.0"
GUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
ZERO_WORKSPACE = "00000000-0000-0000-0000-000000000000"
ITEM_SUFFIXES = {".Notebook": "Notebook", ".DataPipeline": "DataPipeline",
                 ".SemanticModel": "SemanticModel", ".Report": "Report"}

FABRIC_ACTIVITY_TYPES = {
    "TridentNotebook", "InvokePipeline", "Lookup", "ForEach", "IfCondition", "Until", "Switch",
    "SetVariable", "AppendVariable", "Filter", "Wait", "Fail", "Script", "SqlServerStoredProcedure",
    "Copy", "WebActivity", "GetMetadata", "Delete", "PBISemanticModelRefresh", "RefreshDataflow",
    "Office365Outlook", "Teams", "InvokeCopyJob",
}
FIND_VALUE_LINE = re.compile(r"""^\s*-?\s*find_value:\s*["']?([^"'#]+?)["']?\s*(#.*)?$""")
NESTED_ACTIVITY_KEYS = ("activities", "ifTrueActivities", "ifFalseActivities", "defaultActivities")

NOTEBOOK_HEADER = "# Fabric notebook source"
CODE_MARKERS = ("# CELL ********************", "# PARAMETERS CELL ********************")
MARKDOWN_MARKER = "# MARKDOWN ********************"
METADATA_MARKER = "# METADATA ********************"


# ---------------------------------------------------------------- discovery

def find_items(root):
    """All item folders under root, e.g. .../nb_x.Notebook, sorted by path.

    Folders under a 'fixtures' directory are test inputs (some deliberately broken) and are skipped.
    """
    root = Path(root)
    return sorted(
        p for p in root.rglob("*")
        if p.is_dir() and p.suffix in ITEM_SUFFIXES and "fixtures" not in p.relative_to(root).parts
    )


def deployment_find_values(item):
    """Values a fabric-cicd parameter.yml in the same sample replaces at deployment (find_value entries)."""
    # The sample folder is the one directly under 'projects/', e.g. projects/<name>/fabric/nb_x.Notebook
    sample = next((parent for parent in item.parents if parent.parent.name == "projects"), None)
    if sample is None:
        return set()
    values = set()
    for parameter_file in sample.rglob("parameter.yml"):
        for line in parameter_file.read_text(encoding="utf-8").splitlines():
            match = FIND_VALUE_LINE.match(line)
            if match:
                values.add(match.group(1).strip())
    return values


def read_platform(item):
    """The parsed .platform of an item, or None when it is missing or invalid."""
    try:
        return json.loads((item / ".platform").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def logical_ids_by_type(items):
    """{type: {logicalId: item}} for every item with a readable .platform."""
    index = {}
    for item in items:
        platform = read_platform(item)
        if platform:
            item_type = platform.get("metadata", {}).get("type")
            logical_id = platform.get("config", {}).get("logicalId")
            index.setdefault(item_type, {})[logical_id] = item
    return index


# ---------------------------------------------------------------- .platform

def check_platform(item):
    """The .platform exists, uses the 2.0.0 schema, and matches the folder."""
    platform = read_platform(item)
    if platform is None:
        return [".platform missing or not valid JSON"]
    problems = []
    if PLATFORM_SCHEMA not in platform.get("$schema", ""):
        problems.append(".platform $schema is not platformProperties 2.0.0")
    metadata = platform.get("metadata", {})
    if metadata.get("type") != ITEM_SUFFIXES[item.suffix]:
        problems.append(".platform type %r does not match folder suffix %s" % (metadata.get("type"), item.suffix))
    if metadata.get("displayName") != item.stem:
        problems.append(".platform displayName %r differs from folder name %r" % (metadata.get("displayName"), item.stem))
    config = platform.get("config", {})
    if config.get("version") != "2.0":
        problems.append(".platform config.version must be '2.0'")
    if not GUID.match(str(config.get("logicalId", ""))):
        problems.append(".platform logicalId is not a GUID")
    return problems


def duplicate_logical_ids(items):
    """logicalIds used by more than one item: {logicalId: [items]}."""
    seen = {}
    for item in items:
        platform = read_platform(item)
        if platform:
            seen.setdefault(platform.get("config", {}).get("logicalId"), []).append(item)
    return {lid: owners for lid, owners in seen.items() if len(owners) > 1}


# ---------------------------------------------------------------- Notebook

def split_notebook_blocks(text):
    """[(marker, [lines])] in file order; the header lines come first with marker None."""
    blocks = [(None, [])]
    for line in text.splitlines():
        stripped = line.strip()
        if stripped in CODE_MARKERS or stripped in (MARKDOWN_MARKER, METADATA_MARKER):
            blocks.append((stripped, []))
        else:
            blocks[-1][1].append(line)
    return blocks


def meta_json(lines):
    """Parse a METADATA block: the '# META ' prefixed lines form one JSON object."""
    body = [line[len("# META"):] for line in lines if line.startswith("# META")]
    return json.loads("\n".join(body)) if body else None


def check_notebook(item):
    """Header, block structure, META JSON, markdown line style, and code that compiles."""
    path = item / "notebook-content.py"
    if not path.exists():
        return ["notebook-content.py missing"]
    text = path.read_text(encoding="utf-8")
    problems = []
    if not text.startswith(NOTEBOOK_HEADER):
        problems.append("notebook does not start with %r" % NOTEBOOK_HEADER)
    blocks = split_notebook_blocks(text)
    for index, (marker, lines) in enumerate(blocks):
        if marker == METADATA_MARKER:
            problems.extend(_check_meta_block(lines, index))
        elif marker == MARKDOWN_MARKER:
            problems.extend(_check_markdown_lines(lines, index))
        elif marker in CODE_MARKERS:
            problems.extend(_check_code_cell(lines, index, item))
            if index + 1 >= len(blocks) or blocks[index + 1][0] != METADATA_MARKER:
                problems.append("code cell %d is not followed by its METADATA block" % index)
    if not any(marker in CODE_MARKERS for marker, _ in blocks):
        problems.append("notebook has no code cell")
    return problems


def _check_meta_block(lines, index):
    try:
        meta = meta_json(lines)
    except ValueError as error:
        return ["META block %d is not valid JSON (%s)" % (index, error)]
    return [] if meta is not None else ["METADATA block %d has no META lines" % index]


def _check_markdown_lines(lines, index):
    """Markdown content lines are '# text' or exactly '# '; a bare '#' breaks the sync."""
    problems = []
    for line in lines:
        if line == "":
            continue  # blank separator lines between blocks are fine
        if not line.startswith("# "):
            problems.append("markdown block %d has a line not starting with '# ': %r" % (index, line[:40]))
    return problems


def _check_code_cell(lines, index, item):
    code = "\n".join(line for line in lines if not line.lstrip().startswith("%"))
    try:
        compile(code, "%s cell %d" % (item.name, index), "exec")
    except SyntaxError as error:
        return ["code cell %d does not compile: %s" % (index, error)]
    return []


# ---------------------------------------------------------------- DataPipeline

def walk_activities(activities):
    """Every activity, including those nested in ForEach / IfCondition / Until / Switch."""
    for activity in activities:
        yield activity
        props = activity.get("typeProperties", {})
        for key in NESTED_ACTIVITY_KEYS:
            for child in walk_activities(props.get(key, [])):
                yield child
        for case in props.get("cases", []):
            for child in walk_activities(case.get("activities", [])):
                yield child


def check_pipeline(item, index):  # noqa: C901 (kept flat for reading)
    """Structure, activity types, dependsOn, and references to notebooks / child pipelines in the repo."""
    path = item / "pipeline-content.json"
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return ["pipeline-content.json missing or invalid (%s)" % error]
    activities = content.get("properties", {}).get("activities")
    if not isinstance(activities, list) or not activities:
        return ["properties.activities missing or empty"]
    problems = []
    problems.extend(_check_activity_lists(activities))
    bound_ids = deployment_find_values(item)
    for activity in walk_activities(activities):
        problems.extend(_check_activity(activity, index, bound_ids))
    return problems


def _check_activity_lists(activities):
    """Within each activity list: unique names and dependsOn pointing to a sibling."""
    problems = []
    names = [a.get("name") for a in activities]
    for name in set(n for n in names if names.count(n) > 1):
        problems.append("duplicate activity name %r" % name)
    for activity in activities:
        for dependency in activity.get("dependsOn", []):
            if dependency.get("activity") not in names:
                problems.append("%r depends on unknown activity %r" % (activity.get("name"), dependency.get("activity")))
        props = activity.get("typeProperties", {})
        for key in NESTED_ACTIVITY_KEYS:
            if props.get(key):
                problems.extend(_check_activity_lists(props[key]))
        for case in props.get("cases", []):
            problems.extend(_check_activity_lists(case.get("activities", [])))
    return problems


def _check_activity(activity, index, bound_ids):
    name, kind = activity.get("name"), activity.get("type")
    props = activity.get("typeProperties", {})
    if kind == "ExecutePipeline":
        return ["%r uses ADF type ExecutePipeline; Fabric uses InvokePipeline (operationType InvokeFabricPipeline)" % name]
    if kind not in FABRIC_ACTIVITY_TYPES:
        return ["%r has unknown activity type %r" % (name, kind)]
    if kind == "TridentNotebook":
        return _check_reference(name, props.get("notebookId"), props.get("workspaceId"), index.get("Notebook", {}), "notebook", bound_ids)
    if kind == "InvokePipeline":
        problems = []
        if props.get("operationType") != "InvokeFabricPipeline":
            problems.append("%r InvokePipeline needs operationType 'InvokeFabricPipeline'" % name)
        if not activity.get("externalReferences", {}).get("connection"):
            problems.append("%r InvokePipeline needs externalReferences.connection (a pipeline-invoke connection)" % name)
        problems.extend(_check_reference(name, props.get("pipelineId"), props.get("workspaceId"), index.get("DataPipeline", {}), "pipeline", bound_ids))
        return problems
    return []


def _is_expression(value):
    """True for pipeline dynamic content: {"value": "@...", "type": "Expression"}."""
    return isinstance(value, dict) and value.get("type") == "Expression" and str(value.get("value", "")).startswith("@")


def _check_reference(name, item_id, workspace_id, targets, what, bound_ids):
    """A reference is valid in one of two ways.

    - Same-workspace git reference: the id is the target's logicalId and the workspace id is all zeros.
    - Deployment-bound reference: both ids are values that the sample's parameter.yml replaces per stage.
    """
    if _is_expression(item_id):
        # Metadata-driven: the id comes from a config lookup at run time (e.g. one notebook per ForEach item)
        return []
    if item_id in bound_ids and workspace_id in bound_ids | {ZERO_WORKSPACE}:
        return []
    problems = []
    if item_id not in targets:
        problems.append("%r references %s id %r that is neither a %s logicalId in the repo nor bound in parameter.yml" % (name, what, item_id, what))
    if workspace_id != ZERO_WORKSPACE and workspace_id not in bound_ids and not _is_expression(workspace_id):
        problems.append("%r workspaceId %r is neither all zeros nor bound in parameter.yml" % (name, workspace_id))
    return problems


# ---------------------------------------------------------------- SemanticModel

TABLE_LINE = re.compile(r"^table\s+('?)(.+?)\1\s*$")
COLUMN_LINE = re.compile(r"^\tcolumn\s+('?)(.+?)\1(\s*=.*)?$")
REL_ENDPOINT = re.compile(r"^\t(fromColumn|toColumn):\s*('?)(.+?)\2\.('?)(.+?)\4\s*$")


def tmdl_tables(definition):
    """{table: set(columns)} and the list of calculated columns, read from definition/tables/*.tmdl."""
    tables, calculated = {}, []
    for path in sorted((definition / "tables").glob("*.tmdl")):
        table = None
        for line in path.read_text(encoding="utf-8").splitlines():
            table_match = TABLE_LINE.match(line)
            if table_match:
                table = table_match.group(2)
                tables[table] = set()
                continue
            column_match = COLUMN_LINE.match(line)
            if column_match and table:
                tables[table].add(column_match.group(2))
                if column_match.group(3):
                    calculated.append("%s[%s]" % (table, column_match.group(2)))
    return tables, calculated


def check_semantic_model(item):
    """Required files, compatibilityLevel, tables, relationships to existing columns, no calculated columns."""
    problems = []
    try:
        json.loads((item / "definition.pbism").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        problems.append("definition.pbism missing or not valid JSON")
    definition = item / "definition"
    database = definition / "database.tmdl"
    if not database.exists() or "compatibilityLevel" not in database.read_text(encoding="utf-8"):
        problems.append("definition/database.tmdl missing or without compatibilityLevel")
    if not (definition / "model.tmdl").exists():
        problems.append("definition/model.tmdl missing")
    tables, calculated = tmdl_tables(definition) if (definition / "tables").exists() else ({}, [])
    if not tables:
        problems.append("no tables in definition/tables/")
    for column in calculated:
        problems.append("calculated column %s (build it in Gold instead)" % column)
    problems.extend(_check_relationships(definition / "relationships.tmdl", tables))
    return problems


def _check_relationships(path, tables):
    if not path.exists():
        return []
    problems = []
    for line in path.read_text(encoding="utf-8").splitlines():
        match = REL_ENDPOINT.match(line)
        if match:
            table, column = match.group(3), match.group(5)
            if column not in tables.get(table, set()):
                problems.append("relationship %s points to missing column %s.%s" % (match.group(1), table, column))
    return problems


# ---------------------------------------------------------------- Report (PBIR)

def check_report(item):
    """definition.pbir binding, version.json, report.json, pages.json pageOrder, page and visual JSON."""
    problems = []
    try:
        pbir = json.loads((item / "definition.pbir").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ["definition.pbir missing or not valid JSON"]
    by_path = pbir.get("datasetReference", {}).get("byPath", {}).get("path")
    if by_path and not (item / by_path).resolve().is_dir():
        problems.append("definition.pbir byPath %r does not point to an existing model folder" % by_path)
    definition = item / "definition"
    for name in ("version.json", "report.json"):
        problems.extend(_json_problems(definition / name))
    pages_dir = definition / "pages"
    pages_meta = _load_json(pages_dir / "pages.json")
    if pages_meta is None:
        problems.append("definition/pages/pages.json missing or invalid")
        return problems
    folders = {p.name for p in pages_dir.iterdir() if p.is_dir()}
    for page in pages_meta.get("pageOrder", []):
        if page not in folders:
            problems.append("pages.json lists page %r with no folder" % page)
    for folder in sorted(folders):
        problems.extend(_json_problems(pages_dir / folder / "page.json"))
        for visual in sorted((pages_dir / folder / "visuals").glob("*/visual.json")):
            problems.extend(_json_problems(visual))
    return problems


def _load_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _json_problems(path):
    return [] if _load_json(path) is not None else ["%s missing or not valid JSON" % path.as_posix().split("/definition/")[-1]]


# ---------------------------------------------------------------- dispatch

def check_item(item, index):
    """All checks for one item, by type."""
    problems = check_platform(item)
    if item.suffix == ".Notebook":
        problems += check_notebook(item)
    elif item.suffix == ".DataPipeline":
        problems += check_pipeline(item, index)
    elif item.suffix == ".SemanticModel":
        problems += check_semantic_model(item)
    elif item.suffix == ".Report":
        problems += check_report(item)
    return problems
