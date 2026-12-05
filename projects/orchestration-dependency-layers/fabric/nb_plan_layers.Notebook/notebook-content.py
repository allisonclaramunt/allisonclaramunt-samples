# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {}
# META }

# MARKDOWN ********************

# # nb_plan_layers
# Turns the dimension dependencies in the control tables into ordered layers for the pipeline.
# 
# - **Layer rule:** a layer holds only dimensions whose dependencies all sit in earlier layers.
# - **Inside a layer** the notebooks are independent, so the pipeline runs them in parallel.
# - **Between layers** the pipeline runs one layer after another.
# - **Stops early** with a clear error on a missing dependency, a dependency cycle, or a source table owned by two pipelines.
# - **Output:** the layers as JSON, written to a file the pipeline's Lookup reads, and returned as the notebook exit value.

# PARAMETERS CELL ********************

meta_database = "sqldb_meta"
owner_pipeline = "pl_load_dimensions"
plan_path = "Files/orchestration/dimension_layers.json"

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Errors
# One error type per problem, so the pipeline run log names the problem in plain words.

# CELL ********************

import json

from pyspark.sql import functions as F


class MissingDependencyError(ValueError):
    """A dimension depends on a dimension that is not active in the control tables."""


class DependencyCycleError(ValueError):
    """Dimensions depend on each other in a circle, so no order exists."""


class DoubleOwnerError(ValueError):
    """A source table is loaded by more than one pipeline."""

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Read the dependency rows
# The control-table view gives one row per dependency; a dimension without dependencies has a blank `depends_on`.

# CELL ********************

def keep_active_rows(dependency_df):
    """Keep the dimensions switched on in the control table.

    Example: is_active 'X' stays, is_active '' is dropped.
    """
    return dependency_df.filter(F.col("is_active") == "X")


def clean_text(value):
    """Turn a control-table value into a trimmed string; NULL becomes ''.

    Example: " dim_country " -> "dim_country", None -> "".
    """
    if value is None:
        return ""
    return str(value).strip()


def build_dependency_map(rows):
    """Map each dimension to the set of dimensions it depends on.

    Example: rows (dim_region, dim_country) and (dim_country, '')
             -> {"dim_region": {"dim_country"}, "dim_country": set()}
    """
    dependency_map = {}
    for row in rows:
        dimension = clean_text(row["dimension_name"])
        depends_on = clean_text(row["depends_on"])
        # Step 1: every dimension gets an entry, even without dependencies
        dependency_map.setdefault(dimension, set())
        # Step 2: a blank depends_on means "no dependency"
        if depends_on:
            dependency_map[dimension].add(depends_on)
    return dependency_map


def build_notebook_map(rows):
    """Map each dimension to the notebook that builds it.

    Example: -> {"dim_country": {"notebook_name": "nb_build_dim_country", "notebook_id": "0000..."}}
    """
    notebook_map = {}
    for row in rows:
        dimension = clean_text(row["dimension_name"])
        notebook_map[dimension] = {
            "notebook_name": clean_text(row["notebook_name"]),
            "notebook_id": clean_text(row["notebook_id"]),
        }
    return notebook_map

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Check missing dependencies
# A dependency must point at an active dimension. A switched-off or unknown dimension would never be built in this run.

# CELL ********************

def find_missing_dependencies(dependency_map):
    """List (dimension, dependency) pairs whose dependency is not an active dimension.

    Example: {"dim_material": {"dim_material_type"}} -> [("dim_material", "dim_material_type")]
    """
    missing = []
    for dimension in sorted(dependency_map):
        for dependency in sorted(dependency_map[dimension]):
            if dependency not in dependency_map:
                missing.append((dimension, dependency))
    return missing


def check_no_missing_dependencies(dependency_map):
    """Raise MissingDependencyError when a dependency points at no active dimension.

    Example: dim_material needs dim_material_type, which is not in the control tables -> error naming both.
    """
    missing = find_missing_dependencies(dependency_map)
    if not missing:
        return
    lines = []
    for dimension, dependency in missing:
        lines.append("{} depends on {}, which is not an active dimension".format(dimension, dependency))
    raise MissingDependencyError("Missing dependencies:\n  " + "\n  ".join(lines))

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Check cycles
# A depth-first walk over the dependencies. Meeting a dimension that is still on the current path means a cycle.

# CELL ********************

def _walk_for_cycle(dimension, dependency_map, state, path):
    """Walk the dependencies of one dimension; return the cycle path when the walk meets itself.

    state holds "visiting" (on the current path) or "done" (checked, no cycle through it).
    """
    # Step 1: already checked, no cycle passes through here
    if state.get(dimension) == "done":
        return []
    # Step 2: still on the current path, so the walk has come back to itself
    if state.get(dimension) == "visiting":
        start = path.index(dimension)
        return path[start:] + [dimension]
    # Step 3: walk each known dependency (unknown ones are the missing-dependency check's job)
    state[dimension] = "visiting"
    path.append(dimension)
    for dependency in sorted(dependency_map[dimension]):
        if dependency in dependency_map:
            cycle = _walk_for_cycle(dependency, dependency_map, state, path)
            if cycle:
                return cycle
    path.pop()
    state[dimension] = "done"
    return []


def find_cycle(dependency_map):
    """Return one dependency cycle as a path, or [] when there is none.

    Example: {"dim_a": {"dim_b"}, "dim_b": {"dim_a"}} -> ["dim_a", "dim_b", "dim_a"]
    """
    state = {}
    for dimension in sorted(dependency_map):
        cycle = _walk_for_cycle(dimension, dependency_map, state, [])
        if cycle:
            return cycle
    return []


def check_no_cycle(dependency_map):
    """Raise DependencyCycleError when dimensions depend on each other in a circle.

    Example: dim_customer needs dim_region and dim_region needs dim_customer
             -> "dim_customer -> dim_region -> dim_customer"
    """
    cycle = find_cycle(dependency_map)
    if cycle:
        raise DependencyCycleError(
            "Dependency cycle (A -> B means A needs B first): " + " -> ".join(cycle)
        )

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Build the layers
# Each round takes every dimension whose dependencies are already placed. Names are sorted, so the same control rows always give the same plan.

# CELL ********************

def ready_dimensions(remaining, placed, dependency_map):
    """Dimensions not yet placed whose dependencies are all placed, sorted by name.

    Example: remaining {dim_region, dim_customer}, placed {dim_country}
             -> ["dim_region"]  (dim_customer still waits for dim_region)
    """
    ready = []
    for dimension in sorted(remaining):
        if dependency_map[dimension].issubset(placed):
            ready.append(dimension)
    return ready


def build_layers(dependency_map):
    """Group dimensions into ordered layers; a layer only needs earlier layers.

    Example: {"dim_country": set(), "dim_region": {"dim_country"}}
             -> [["dim_country"], ["dim_region"]]
    """
    layers = []
    placed = set()
    remaining = set(dependency_map)
    while remaining:
        # Step 1: take every dimension that can run now
        layer = ready_dimensions(remaining, placed, dependency_map)
        # Step 2: no progress means a cycle or a missing dependency (the checks run first)
        if not layer:
            raise DependencyCycleError(
                "No dimension can run next. Still waiting: " + ", ".join(sorted(remaining))
            )
        # Step 3: place the layer and go on with the rest
        layers.append(layer)
        placed.update(layer)
        remaining.difference_update(layer)
    return layers

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Check source table ownership
# Each SAP table, per source system, has exactly one active owning pipeline. The query in `02_meta_source_owner.sql` does the same check in the database.

# CELL ********************

def find_double_owned_tables(owner_df):
    """Active source tables mapped to more than one pipeline, one row per table.

    Example: SYS_A.KNA1 owned by pl_load_dimensions and pl_load_legacy_masterdata
             -> one row with owner_count 2 and both pipeline names.
    """
    # Step 1: switched-off mappings do not count
    active = owner_df.filter(F.col("is_active") == "X")
    # Step 2: count distinct owners per table
    per_table = active.groupBy("source_system", "source_table").agg(
        F.countDistinct("owner_pipeline").alias("owner_count"),
        F.sort_array(F.collect_set("owner_pipeline")).alias("owner_pipelines"),
    )
    # Step 3: keep the tables with more than one owner
    doubles = per_table.filter(F.col("owner_count") > 1)
    return doubles.orderBy("source_system", "source_table")


def double_owned_tables_of(owner_df, pipeline_name):
    """The double-owned tables that involve one pipeline.

    Example: pipeline_name "pl_load_dimensions" -> SYS_A.KNA1 only, not SYS_A.BKPF.
    """
    doubles = find_double_owned_tables(owner_df)
    return doubles.filter(F.array_contains(F.col("owner_pipelines"), pipeline_name))


def check_single_owner(owner_df, pipeline_name):
    """Raise DoubleOwnerError when a table of this pipeline has another active owner.

    Example: -> "SYS_A.KNA1 is owned by pl_load_dimensions, pl_load_legacy_masterdata"
    """
    rows = double_owned_tables_of(owner_df, pipeline_name).collect()
    if not rows:
        return
    lines = []
    for row in rows:
        owners = ", ".join(row["owner_pipelines"])
        lines.append("{}.{} is owned by {}".format(row["source_system"], row["source_table"], owners))
    raise DoubleOwnerError("Source tables with more than one owner:\n  " + "\n  ".join(lines))

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Plan and JSON output
# The pipeline's Lookup reads `{"layers": [{"layer": 1, "items": [...]}, ...]}`; each item carries what the layer pipeline needs to run one notebook.

# CELL ********************

def plan_layers(dependency_df):
    """Run the checks and return the ordered layers of the active dimensions.

    Example: the seed control rows -> 4 layers, dim_country in layer 1, dim_production_order in layer 4.
    """
    # Step 1: active dimensions only
    rows = keep_active_rows(dependency_df).collect()
    dependency_map = build_dependency_map(rows)
    # Step 2: stop early with a clear message
    check_no_missing_dependencies(dependency_map)
    check_no_cycle(dependency_map)
    # Step 3: layer them
    return build_layers(dependency_map)


def layers_to_plan(layers, notebook_map):
    """Shape the layers for the pipeline, numbering layers from 1.

    Example: [["dim_country"]] -> {"layers": [{"layer": 1, "items": [{"dimension_name": "dim_country", ...}]}]}
    """
    plan_layers_list = []
    for position, layer in enumerate(layers, start=1):
        items = []
        for dimension in layer:
            notebook = notebook_map[dimension]
            items.append({
                "dimension_name": dimension,
                "notebook_name": notebook["notebook_name"],
                "notebook_id": notebook["notebook_id"],
            })
        plan_layers_list.append({"layer": position, "items": items})
    return {"layers": plan_layers_list}


def plan_to_json(plan):
    """Serialise the plan with sorted keys, so the same plan always gives the same text.

    Example: {"layers": []} -> '{"layers": []}'
    """
    return json.dumps(plan, sort_keys=True)


def build_plan_json(dependency_df, owner_df, pipeline_name):
    """The whole step: ownership check, layers, JSON text for the pipeline.

    Example: build_plan_json(dependency_df, owner_df, "pl_load_dimensions") -> '{"layers": [...]}'
    """
    # Step 1: one owner per source table of this pipeline
    check_single_owner(owner_df, pipeline_name)
    # Step 2: ordered layers of the active dimensions
    layers = plan_layers(dependency_df)
    # Step 3: attach the notebook of each dimension and serialise
    notebook_map = build_notebook_map(keep_active_rows(dependency_df).collect())
    return plan_to_json(layers_to_plan(layers, notebook_map))

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Run in Fabric
# Reads the control tables from the metadata database, writes the plan file for the Lookup and returns the same JSON as exit value.

# CELL ********************

# fabric-only
# Step 1: read the control tables from the metadata database (Spark connector for Fabric SQL databases)
import com.microsoft.sqlserver.jdbc.spark  # noqa: F401  (adds spark.read.mssql)
from com.microsoft.sqlserver.jdbc.spark import Constants

dependency_df = spark.read.option(Constants.DatabaseName, meta_database).mssql("meta.v_dimension_dependency")
owner_df = spark.read.option(Constants.DatabaseName, meta_database).mssql("meta.source_table_owner")

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

# fabric-only
# Step 2: plan, write the file the Lookup reads, and hand the same JSON back to the pipeline
plan_json = build_plan_json(dependency_df, owner_df, owner_pipeline)
notebookutils.fs.put(plan_path, plan_json, True)
notebookutils.notebook.exit(plan_json)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
