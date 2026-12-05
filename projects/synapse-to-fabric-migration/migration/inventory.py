"""Scan the Synapse export in current/ and write migration/inventory.csv: one row per object to migrate.

Columns: object, type, complexity (Low / Medium / High), reason, target_item, wave.

How the complexity is decided, so two people get the same answer:
- pipelines and notebooks: the converters run in memory. No manual-review line = Low; only checks or
  small edits = Medium; anything to rebuild by hand = High.
- SQL objects: tsql_compat.py findings. None = Low; only local edits (remove an option, swap a type) =
  Medium; a redesign (materialized view, external table) = High.
- platform objects (workspace, pools, linked services, datasets): fixed rules below.

Waves: 1 = platform and table structures, 2 = ingestion and Spark, 3 = serving SQL and the
orchestrating pipelines (the parent pipeline is cut over last, together with its schedule).

Usage (from the project folder):
    python migration/inventory.py        # writes migration/inventory.csv and prints it

Example:
    rows = build_inventory(SAMPLE / "current", mapping)
    rows[0]  # {"object": "<workspaceName>", "type": "workspace", "complexity": "Low", ...}
"""

import csv
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import convert_notebook  # noqa: E402
import convert_pipeline  # noqa: E402
import tsql_compat  # noqa: E402

SAMPLE = HERE.parent
COLUMNS = ["object", "type", "complexity", "reason", "target_item", "wave"]

SQL_OBJECT = re.compile(
    r"\bCREATE\s+(MATERIALIZED\s+VIEW|EXTERNAL\s+TABLE|EXTERNAL\s+DATA\s+SOURCE|EXTERNAL\s+FILE\s+FORMAT|TABLE|VIEW|PROCEDURE|PROC)\s+([\w\.\[\]]+)",
    re.IGNORECASE,
)
SQL_WAVE = {"table": 1, "external table": 1, "external data source": 1, "external file format": 1,
            "view": 3, "materialized view": 3, "procedure": 3}


# ---------------------------------------------------------------- shared helpers

def row(obj, kind, complexity, reason, target, wave):
    """One inventory row."""
    return {"object": obj, "type": kind, "complexity": complexity, "reason": reason, "target_item": target, "wave": wave}


def complexity_of(review_lines):
    """High if any line needs a rebuild, Medium if any needs a check, Low when there is none."""
    efforts = set(line["effort"] for line in review_lines)
    if "High" in efforts:
        return "High"
    return "Medium" if efforts else "Low"


def review_reason(review_lines, automatic):
    """Reason text: the review findings, or what was converted automatically."""
    if review_lines:
        return "; ".join(sorted(set(line["finding"] for line in review_lines)))
    return "converts automatically: " + automatic


def unique(values):
    """Values without repeats, first occurrence kept. Example: [a, b, a] -> [a, b]."""
    seen = []
    for value in values:
        if value not in seen:
            seen.append(value)
    return seen


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ---------------------------------------------------------------- ARM: workspace, pools, linked services

def arm_object_name(name_expression, variables):
    """Name of an ARM child resource. Examples:
    "[concat(parameters('workspaceName'), '/ls_adls_lake')]" -> "ls_adls_lake"
    "[concat(parameters('workspaceName'), '/', variables('sqlPoolName'))]" -> variables["sqlPoolName"]
    "[parameters('workspaceName')]" -> "<workspaceName>"
    """
    variable = re.search(r"variables\('([^']+)'\)", name_expression)
    if variable:
        return variables[variable.group(1)]
    literal = re.search(r"'/([^']+)'", name_expression)
    if literal:
        return literal.group(1)
    parameter = re.search(r"parameters\('([^']+)'\)", name_expression)
    return "<%s>" % parameter.group(1) if parameter else name_expression


def inventory_arm(arm, mapping):
    """Rows for the workspace, its pools and its linked services."""
    rows = []
    variables = arm.get("variables", {})
    for resource in arm["resources"]:
        kind = resource["type"].split("/")[-1]
        name = arm_object_name(resource["name"], variables)
        if kind == "workspaces":
            rows.append(row(name, "workspace", "Low", "one Fabric workspace per stage, connected to git; no publish branch",
                            "Fabric workspaces DEV / QA / PROD", 1))
        elif kind == "sqlPools":
            warehouse = mapping["sql_pools"].get(name, {}).get("warehouse", "?")
            rows.append(row(name, "dedicated SQL pool", "Medium", "data reloaded and T-SQL rewritten (see the SQL rows)",
                            "Warehouse %s" % warehouse, 1))
        elif kind == "bigDataPools":
            rows.append(row(name, "Spark pool", "Low", "node size and autoscale move to an environment",
                            "Fabric environment %s" % mapping["spark_pools"].get(name, "?"), 1))
        elif kind == "linkedServices":
            rows.append(linked_service_row(name, resource["properties"]["type"], mapping))
    return rows


def linked_service_row(name, service_type, mapping):
    """A linked service becomes a Fabric connection; the data lake also gets a OneLake shortcut."""
    connection = mapping["linked_services"].get(name)
    if connection is None:
        return row(name, "linked service (%s)" % service_type, "High", "no connection in the mapping", "?", 1)
    target = "connection %s" % connection
    reason = "becomes a Fabric connection"
    if service_type == "AzureBlobFS":
        target += " + OneLake shortcut lh_bronze/Files/raw"
        reason += "; notebooks read the container through a shortcut"
    return row(name, "linked service (%s)" % service_type, "Low", reason, target, 1)


# ---------------------------------------------------------------- datasets, pipelines, notebooks

def pipelines_using(dataset_name, pipelines):
    """Names of the pipelines whose activities reference a dataset."""
    return sorted(name for name, pipeline in pipelines.items() if '"%s"' % dataset_name in json.dumps(pipeline))


def inventory_datasets(datasets, pipelines):
    """Fabric pipelines have no datasets: each one is inlined into the activities that use it."""
    rows = []
    for name in sorted(datasets):
        users = ", ".join(pipelines_using(name, pipelines)) or "no pipeline"
        rows.append(row(name, "dataset", "Low", "inlined into the Copy activity: Fabric pipelines have no datasets",
                        "inlined in %s" % users, 2))
    return rows


def activity_types(activities):
    """Sorted activity types of a pipeline, inner activities included."""
    types = set()
    for activity in activities:
        types.add(activity["type"])
        props = activity.get("typeProperties", {})
        for key in convert_pipeline.NESTED_KEYS:
            types.update(activity_types(props.get(key, [])))
    return sorted(types)


def inventory_pipelines(pipelines, datasets, mapping):
    """One row per pipeline; the converter decides the complexity."""
    rows = []
    for name in sorted(pipelines):
        result = convert_pipeline.convert_pipeline(pipelines[name], datasets, mapping)
        types = activity_types(pipelines[name]["properties"]["activities"])
        wave = 3 if "ExecutePipeline" in types else 2
        reason = review_reason(result["manual_review"], ", ".join(types))
        rows.append(row(name, "pipeline", complexity_of(result["manual_review"]), reason, "%s.DataPipeline" % name, wave))
    return rows


def inventory_notebooks(folder, mapping):
    """One row per notebook; the converter decides the complexity."""
    rows = []
    for path in sorted(Path(folder).glob("*.ipynb")):
        result = convert_notebook.convert_notebook(path.stem, load_json(path), mapping)
        changes = "; ".join(unique(note.split(": ", 1)[-1] for note in result["notes"]))
        reason = review_reason(result["manual_review"], changes)
        rows.append(row(path.stem, "notebook", complexity_of(result["manual_review"]), reason, "%s.Notebook" % path.stem, 2))
    return rows


# ---------------------------------------------------------------- SQL objects

def split_batches(sql):
    """T-SQL batches separated by GO lines."""
    return [batch for batch in re.split(r"(?im)^\s*GO\s*$", sql) if batch.strip()]


def sql_object(batch):
    """(object type, object name) created by a batch, or None (e.g. CREATE SCHEMA). Comments are ignored."""
    match = SQL_OBJECT.search(tsql_compat.code_only(batch))
    if not match:
        return None
    kind = " ".join(match.group(1).lower().split())
    kind = "procedure" if kind == "proc" else kind
    return kind, match.group(2).replace("[", "").replace("]", "")


def inventory_sql(folder, mapping):
    """One row per CREATE TABLE / VIEW / PROCEDURE / EXTERNAL ... in the SQL pool scripts."""
    rows = []
    for path in sorted(Path(folder).glob("*.sql")):
        for batch in split_batches(path.read_text(encoding="utf-8")):
            created = sql_object(batch)
            if created is None:
                continue
            kind, name = created
            findings = tsql_compat.check_sql(batch, source=path.name)
            rules = sorted(set(f["rule"] for f in findings))
            reason = ("tsql_compat: " + ", ".join(rules)) if rules else "no compatibility finding"
            target = mapping["sql_objects"].get(name, "wh_sales.%s" % name)
            rows.append(row(name, "SQL %s" % kind, tsql_compat.effort_of(findings), reason, target, SQL_WAVE[kind]))
    return rows


# ---------------------------------------------------------------- all together

def build_inventory(current, mapping):
    """Every row, in a fixed order: platform, datasets, pipelines, notebooks, SQL; then by wave."""
    current = Path(current)
    pipelines = convert_pipeline.load_json_folder(current / "pipelines")
    datasets = convert_pipeline.load_json_folder(current / "datasets")
    rows = inventory_arm(load_json(current / "arm" / "synapse_workspace.json"), mapping)
    rows += inventory_datasets(datasets, pipelines)
    rows += inventory_pipelines(pipelines, datasets, mapping)
    rows += inventory_notebooks(current / "notebooks", mapping)
    rows += inventory_sql(current / "sqlpool", mapping)
    return sorted(rows, key=lambda r: r["wave"])  # stable: keeps the order inside a wave


def write_inventory(rows, path):
    with open(str(path), "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    mapping = load_json(HERE / "mapping.json")
    rows = build_inventory(SAMPLE / "current", mapping)
    write_inventory(rows, HERE / "inventory.csv")
    for r in rows:
        print("wave %d  %-7s %-24s %s" % (r["wave"], r["complexity"], r["object"], r["type"]))
    print("%d objects -> migration/inventory.csv" % len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
