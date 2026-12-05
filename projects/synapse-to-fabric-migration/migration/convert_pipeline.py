"""Convert Synapse pipeline JSON into Fabric DataPipeline items (git format).

What changes:
- SynapseNotebook -> TridentNotebook: notebookId = the notebook's logicalId, workspaceId all zeros.
  The Spark pool and session sizing are dropped and listed for manual review (a Fabric environment holds them).
- ExecutePipeline -> InvokePipeline: operationType InvokeFabricPipeline, pipelineId = the child's logicalId,
  externalReferences.connection = the pipeline-invoke connection placeholder.
- SqlPoolStoredProcedure -> SqlServerStoredProcedure on the Fabric Warehouse that replaces the SQL pool.
- Copy: the datasets are inlined (Fabric pipelines have no datasets); each linked service becomes a
  connection placeholder.
- ForEach / IfCondition / Until / Switch: their inner activities are converted the same way.
- Activities that are the same in both (Lookup, SetVariable, Wait, Fail, ...) are copied as they are.
- Anything else is replaced by a Fail activity with the same name, so the pipeline still imports and the
  dependencies stay intact, but a run stops there loudly. It goes to the manual review list.

Usage (from the project folder):
    python migration/convert_pipeline.py      # current/pipelines -> target/fabric, review list in migration/

Example:
    result = convert_pipeline(synapse_json, datasets, mapping)
    result["content"]        # {"properties": {...}} for pipeline-content.json
    result["manual_review"]  # [{"item", "activity", "effort", "finding", "action"}]
"""

import copy
import csv
import json
import sys
from pathlib import Path

SAMPLE = Path(__file__).resolve().parent.parent
PLATFORM_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json"

SAME_IN_BOTH = {
    "Lookup", "SetVariable", "AppendVariable", "Filter", "Wait", "Fail", "Script",
    "WebActivity", "GetMetadata", "Delete", "SqlServerStoredProcedure",
}
CONTAINERS = {"ForEach", "IfCondition", "Until", "Switch"}
NESTED_KEYS = ("activities", "ifTrueActivities", "ifFalseActivities", "defaultActivities")
SPARK_SESSION_KEYS = ("sparkPool", "executorSize", "driverSize", "numExecutors", "conf", "configurationType", "targetSparkConfiguration")
REVIEW_COLUMNS = ["item", "activity", "effort", "finding", "action"]


# ---------------------------------------------------------------- small helpers

def logical_id(mapping, name, item_type):
    """logicalId of a Fabric item from the mapping, or None when it is not mapped (or of another type)."""
    item = mapping["items"].get(name)
    if item and item["type"] == item_type:
        return item["logicalId"]
    return None


def review(review_list, item, activity, finding, action, effort="Medium"):
    """Add one manual-review line. effort: Medium = check or small edit, High = rebuild by hand."""
    review_list.append({"item": item, "activity": activity, "effort": effort, "finding": finding, "action": action})


def fail_placeholder(activity, reason):
    """A Fail activity that keeps the original name and dependencies. Example reason: 'ExecuteDataFlow df_x'."""
    return {
        "name": activity["name"],
        "description": "NOT MIGRATED: %s. See the manual review list." % reason,
        "type": "Fail",
        "dependsOn": copy.deepcopy(activity.get("dependsOn", [])),
        "typeProperties": {
            "message": "Not migrated yet: %s" % reason,
            "errorCode": "MIGRATION_MANUAL_REVIEW",
        },
    }


def base_activity(activity, new_type):
    """The parts every activity keeps: name, description, dependsOn, policy, userProperties."""
    converted = {"name": activity["name"]}
    if activity.get("description"):
        converted["description"] = activity["description"]
    converted["type"] = new_type
    converted["dependsOn"] = copy.deepcopy(activity.get("dependsOn", []))
    for key in ("policy", "userProperties"):
        if key in activity:
            converted[key] = copy.deepcopy(activity[key])
    return converted


# ---------------------------------------------------------------- datasets (Copy)

def substitute_dataset_parameters(value, passed):
    """Replace '@dataset().x' expressions with the value the activity passes for x.

    Example: {"value": "@dataset().table_name", "type": "Expression"} with passed
    {"table_name": {"value": "@pipeline().parameters.table_name", "type": "Expression"}}
    -> {"value": "@pipeline().parameters.table_name", "type": "Expression"}.
    Returns (new_value, unresolved_names).
    """
    if isinstance(value, dict) and value.get("type") == "Expression":
        text = str(value.get("value", ""))
        if text.startswith("@dataset()."):
            name = text[len("@dataset()."):]
            if name in passed:
                return copy.deepcopy(passed[name]), []
            return value, [name]
        if "dataset()" in text:
            return value, [text]
        return value, []
    if isinstance(value, dict):
        result, missing = {}, []
        for key, inner in value.items():
            result[key], inner_missing = substitute_dataset_parameters(inner, passed)
            missing.extend(inner_missing)
        return result, missing
    if isinstance(value, list):
        result, missing = [], []
        for inner in value:
            new_inner, inner_missing = substitute_dataset_parameters(inner, passed)
            result.append(new_inner)
            missing.extend(inner_missing)
        return result, missing
    return value, []


def dataset_settings(reference, datasets, mapping, item, activity_name, review_list):
    """Inline one DatasetReference as Fabric datasetSettings, or None when it cannot be resolved."""
    dataset = datasets.get(reference["referenceName"])
    if dataset is None:
        review(review_list, item, activity_name, "dataset %s not found in the export" % reference["referenceName"],
               "Add the dataset JSON to current/datasets and convert again", effort="High")
        return None
    props = dataset["properties"]
    linked_service = props["linkedServiceName"]["referenceName"]
    connection = mapping["linked_services"].get(linked_service)
    if connection is None:
        review(review_list, item, activity_name, "linked service %s has no connection in the mapping" % linked_service,
               "Create the Fabric connection and add it to migration/mapping.json", effort="High")
        return None
    type_properties, missing = substitute_dataset_parameters(props.get("typeProperties", {}), reference.get("parameters", {}))
    if missing:
        review(review_list, item, activity_name, "dataset %s: parameter expression(s) not resolved: %s"
               % (reference["referenceName"], ", ".join(missing)), "Inline the dataset settings by hand", effort="High")
        return None
    return {
        "annotations": [],
        "type": props["type"],
        "schema": copy.deepcopy(props.get("schema", [])),
        "typeProperties": type_properties,
        "externalReferences": {"connection": connection},
    }


def convert_copy(activity, datasets, mapping, item, review_list):
    """Copy: source and sink get their dataset inlined; inputs / outputs disappear."""
    settings_in = dataset_settings(activity["inputs"][0], datasets, mapping, item, activity["name"], review_list)
    settings_out = dataset_settings(activity["outputs"][0], datasets, mapping, item, activity["name"], review_list)
    if settings_in is None or settings_out is None:
        return fail_placeholder(activity, "Copy %s (dataset or connection not resolved)" % activity["name"])
    converted = base_activity(activity, "Copy")
    props = copy.deepcopy(activity["typeProperties"])
    props["source"]["datasetSettings"] = settings_in
    props["sink"]["datasetSettings"] = settings_out
    if props.get("enableStaging"):
        review(review_list, item, activity["name"], "Copy uses staging", "Set the staging connection in Fabric")
    converted["typeProperties"] = props
    return converted


# ---------------------------------------------------------------- notebooks, child pipelines, SQL pool

def convert_notebook_activity(activity, mapping, item, review_list):
    """SynapseNotebook -> TridentNotebook with the notebook's logicalId."""
    props = activity["typeProperties"]
    notebook = props["notebook"]["referenceName"]
    notebook_id = logical_id(mapping, notebook, "Notebook")
    if notebook_id is None:
        review(review_list, item, activity["name"], "notebook %s is not in the mapping" % notebook,
               "Migrate the notebook and add its logicalId to migration/mapping.json", effort="High")
        return fail_placeholder(activity, "SynapseNotebook %s (notebook not migrated)" % notebook)
    # The pool reference alone is dropped silently (the workspace pool runs it); explicit sizing needs a person
    sizing = [key for key in SPARK_SESSION_KEYS if key in props and key != "sparkPool"]
    if sizing:
        pool = props.get("sparkPool", {}).get("referenceName", "-")
        review(review_list, item, activity["name"], "Spark pool %s and session sizing (%s) dropped" % (pool, ", ".join(sizing)),
               "Put the sizing in the Fabric environment %s" % mapping["spark_pools"].get(pool, "of the workspace"))
    converted = base_activity(activity, "TridentNotebook")
    converted["typeProperties"] = {
        "notebookId": notebook_id,
        "workspaceId": mapping["workspace_id"],
        "parameters": copy.deepcopy(props.get("parameters", {})),
    }
    return converted


def convert_execute_pipeline(activity, mapping, item, review_list):
    """ExecutePipeline -> InvokePipeline (InvokeFabricPipeline) with the child's logicalId."""
    props = activity["typeProperties"]
    child = props["pipeline"]["referenceName"]
    child_id = logical_id(mapping, child, "DataPipeline")
    if child_id is None:
        review(review_list, item, activity["name"], "child pipeline %s is not in the mapping" % child,
               "Migrate the child pipeline and add its logicalId to migration/mapping.json", effort="High")
        return fail_placeholder(activity, "ExecutePipeline %s (child not migrated)" % child)
    converted = base_activity(activity, "InvokePipeline")
    converted["policy"] = activity.get("policy", {"secureInput": False})
    converted["typeProperties"] = {
        "operationType": "InvokeFabricPipeline",
        "pipelineId": child_id,
        "workspaceId": mapping["workspace_id"],
        "waitOnCompletion": props.get("waitOnCompletion", True),
        "parameters": copy.deepcopy(props.get("parameters", {})),
    }
    converted["externalReferences"] = {"connection": mapping["pipeline_invoke_connection"]}
    return converted


def convert_sql_pool_procedure(activity, mapping, item, review_list):
    """SqlPoolStoredProcedure -> SqlServerStoredProcedure on the Warehouse that replaces the pool."""
    pool = activity.get("sqlPool", {}).get("referenceName")
    target = mapping["sql_pools"].get(pool)
    if target is None:
        review(review_list, item, activity["name"], "SQL pool %s is not in the mapping" % pool,
               "Add the target Warehouse to migration/mapping.json", effort="High")
        return fail_placeholder(activity, "SqlPoolStoredProcedure on %s (no target Warehouse)" % pool)
    procedure = activity["typeProperties"]["storedProcedureName"]
    review(review_list, item, activity["name"], "procedure %s now runs on Warehouse %s" % (procedure, target["warehouse"]),
           "Deploy the rewritten procedure (target/warehouse) before the first run; check its parameters")
    converted = base_activity(activity, "SqlServerStoredProcedure")
    converted["typeProperties"] = copy.deepcopy(activity["typeProperties"])
    converted["linkedService"] = {
        "name": target["warehouse"],
        "properties": {
            "annotations": [],
            "type": "DataWarehouse",
            "typeProperties": {
                "endpoint": target["endpoint"],
                "artifactId": target["artifactId"],
                "workspaceId": mapping["workspace_id"],
            },
        },
    }
    return converted


# ---------------------------------------------------------------- dispatch

def convert_activities(activities, datasets, mapping, item, review_list):
    """Convert a list of activities, keeping their order."""
    return [convert_activity(a, datasets, mapping, item, review_list) for a in activities]


def convert_container(activity, datasets, mapping, item, review_list):
    """ForEach / IfCondition / Until / Switch: same shape, inner activities converted."""
    converted = copy.deepcopy(activity)
    props = converted.get("typeProperties", {})
    for key in NESTED_KEYS:
        if key in props:
            props[key] = convert_activities(props[key], datasets, mapping, item, review_list)
    for case in props.get("cases", []):
        case["activities"] = convert_activities(case.get("activities", []), datasets, mapping, item, review_list)
    return converted


def convert_activity(activity, datasets, mapping, item, review_list):
    """One activity, by type. Unknown types become a Fail placeholder plus a manual-review line."""
    kind = activity.get("type")
    if kind == "SynapseNotebook":
        return convert_notebook_activity(activity, mapping, item, review_list)
    if kind == "ExecutePipeline":
        return convert_execute_pipeline(activity, mapping, item, review_list)
    if kind == "SqlPoolStoredProcedure":
        return convert_sql_pool_procedure(activity, mapping, item, review_list)
    if kind == "Copy":
        return convert_copy(activity, datasets, mapping, item, review_list)
    if kind in CONTAINERS:
        return convert_container(activity, datasets, mapping, item, review_list)
    if kind in SAME_IN_BOTH:
        return copy.deepcopy(activity)
    review(review_list, item, activity.get("name"), "activity type %s has no Fabric equivalent here" % kind,
           "Rebuild it (e.g. a data flow as a notebook or Dataflow Gen2); a Fail placeholder stands in", effort="High")
    return fail_placeholder(activity, "%s %s" % (kind, activity.get("name")))


def convert_pipeline(synapse, datasets, mapping):
    """One Synapse pipeline -> {"name", "content", "manual_review"}."""
    name = synapse["name"]
    review_list = []
    props = synapse["properties"]
    content = {"properties": {}}
    for key in ("description", "parameters", "variables"):
        if key in props:
            content["properties"][key] = copy.deepcopy(props[key])
    content["properties"]["activities"] = convert_activities(props["activities"], datasets, mapping, name, review_list)
    if logical_id(mapping, name, "DataPipeline") is None:
        review(review_list, name, "-", "pipeline has no logicalId in the mapping", "Add it to migration/mapping.json")
    return {"name": name, "content": content, "manual_review": review_list}


# ---------------------------------------------------------------- files

def platform_file(display_name, item_type, logical):
    """The .platform of a Fabric item in git format."""
    return {
        "$schema": PLATFORM_SCHEMA,
        "metadata": {"type": item_type, "displayName": display_name},
        "config": {"version": "2.0", "logicalId": logical},
    }


def write_lf(path, text):
    """Write a text file with LF line endings on every OS (git stores the projects with LF)."""
    with open(str(path), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def dump_json(data):
    """JSON as the projects store it: 2-space indent, a final newline."""
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def load_json_folder(folder):
    """{name: parsed JSON} of every .json file in a folder, keyed by its "name" field."""
    result = {}
    for path in sorted(Path(folder).glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        result[data["name"]] = data
    return result


def write_item(result, mapping, out_folder):
    """Write <name>.DataPipeline/.platform and pipeline-content.json; return the item folder."""
    folder = Path(out_folder) / (result["name"] + ".DataPipeline")
    folder.mkdir(parents=True, exist_ok=True)
    logical = logical_id(mapping, result["name"], "DataPipeline")
    write_lf(folder / ".platform", dump_json(platform_file(result["name"], "DataPipeline", logical)))
    write_lf(folder / "pipeline-content.json", dump_json(result["content"]))
    return folder


def write_review(rows, path):
    """The manual review list as CSV."""
    with open(str(path), "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=REVIEW_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def convert_all(pipelines_folder, datasets_folder, mapping, out_folder):
    """Convert every pipeline of a folder; return the list of results."""
    datasets = load_json_folder(datasets_folder)
    results = []
    for synapse in load_json_folder(pipelines_folder).values():
        result = convert_pipeline(synapse, datasets, mapping)
        write_item(result, mapping, out_folder)
        results.append(result)
    return results


def main():
    mapping = json.loads((SAMPLE / "migration" / "mapping.json").read_text(encoding="utf-8"))
    results = convert_all(SAMPLE / "current" / "pipelines", SAMPLE / "current" / "datasets", mapping, SAMPLE / "target" / "fabric")
    rows = [line for result in results for line in result["manual_review"]]
    write_review(rows, SAMPLE / "migration" / "review_pipelines.csv")
    for result in results:
        print("%-22s %d manual review line(s)" % (result["name"], len(result["manual_review"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
