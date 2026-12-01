# Sample: dependency-layered dimension load and idempotent snapshots

A self-contained sample of a pattern I use in Microsoft Fabric data platforms. All names and data are fictitious.

## What it shows

- **Layers from config.** Dimension dependencies live in the metadata database. A notebook turns them into ordered layers: a layer holds only dimensions whose dependencies sit in earlier layers. The same config always gives the same plan.
- **Clear stops before any load.** The planner refuses to run on a missing dependency, a dependency cycle (with its path), or a source table owned by two pipelines.
- **Parallel inside, sequential between.** The parent pipeline walks the layers one after another. A child pipeline runs the notebooks of one layer in parallel, with a bounded batch and retries.
- **No fact build on half-built dimensions.** After a failed layer, the remaining layers are skipped and a Fail activity stops the run before the fact build.
- **One owner per source table.** A config table and a check query list tables with more than one active owning pipeline.
- **Snapshots that add one day.** The daily snapshot is written with a Delta `replaceWhere` on the snapshot date, so a rerun replaces that day. The incremental snapshot stores only new, changed and gone keys instead of rewriting history.

See [diagram.md](diagram.md) for the flow.

## Diagrams

![Layers](diagrams/01_layers.svg)

The planner turns the dependency rows into four ordered layers: a dimension sits one layer after the last dimension it needs.

![Pipeline run](diagrams/02_pipeline_run.svg)

The parent pipeline runs the layers one after another through a child pipeline that runs the notebooks of one layer in parallel; after a failed layer the later layers are skipped and the run stops before the fact build.

![Snapshot](diagrams/03_snapshot.svg)

The snapshot notebook writes one day with `replaceWhere`, so a rerun replaces that day, and the incremental table stores only the new, changed and gone keys.

The diagrams are drawn by [diagrams/source/diagrams.py](diagrams/source/diagrams.py) with the shared toolkit in [tools/diagrams](../../tools/diagrams/README.md).

## How it runs in Fabric

1. `pl_load_dimensions` runs `nb_plan_layers`. It reads `meta.v_dimension_dependency` and `meta.source_table_owner`, runs the checks, and writes `{"layers": [{"layer": 1, "items": [...]}, ...]}` to `Files/orchestration/dimension_layers.json` in `lh_gold`.
2. A Lookup reads that file.
3. A sequential ForEach runs one child pipeline per layer. The child runs each item's notebook (`@item().notebook_id`) in parallel.
4. A failed child sets `layer_failed`; later iterations skip their layer, and the gate after the loop fails the run before the fact build.

The snapshot notebook reads one day of SAP stock (MARD fields), takes the day from the data, and writes both snapshots with `replaceWhere` on that day.

## Design notes

- **`depends_on` has no foreign key.** A dependency must point at an *active* dimension, which a foreign key cannot express. The planner checks it, and the SQL script has the same check as a query.
- **Changes are measured against the state before the day.** That is why a rerun of the same day finds the same rows, even after the first run has written them.
- **`replaceWhere` rather than `MERGE` for the change rows.** A corrected rerun also removes rows that the first run wrote and the rerun no longer finds.
- **An empty source batch is refused.** Otherwise the incremental snapshot would mark every key as gone.
- **Writes are local-checkable.** `table_after_replace_where` mirrors what Delta leaves after the write, so the tests can prove a rerun changes nothing.

## Files

```
orchestration-dependency-layers/
├── diagram.md
├── diagrams/                           the three diagrams above; source/diagrams.py draws them
├── deploy/
│   └── parameter.yml                      fabric-cicd find/replace for the lh_gold id per environment
├── sql/
│   ├── 01_meta_dimension_dependency.sql   dimensions, dependencies, planner view, missing-dependency check
│   └── 02_meta_source_owner.sql           owner table, double-owner check, enforcement step
├── fabric/
│   ├── nb_plan_layers.Notebook/           checks, topological layers, JSON plan
│   ├── nb_write_snapshot.Notebook/        daily and incremental snapshot logic, Delta writes
│   ├── pl_load_dimensions.DataPipeline/   plan, Lookup, sequential layers, failure gate, fact build
│   └── pl_load_dimension_layer.DataPipeline/  parallel notebooks of one layer, with retries
├── data/
│   ├── dimension_dependency_valid.csv     12 active dimensions, 1 switched off
│   ├── dimension_dependency_cycle.csv     dim_customer and dim_region need each other
│   ├── dimension_dependency_missing.csv   an unknown and a switched-off dependency
│   ├── source_table_owner.csv             two tables with two owners, one switched-off mapping
│   ├── stock_source_today.csv             one day of stock, SYS_A and SYS_B
│   ├── stock_daily_history.csv            two stored days of the daily snapshot
│   └── stock_change_history.csv           change rows of the incremental snapshot
└── tests/
    ├── test_dimension_layers.py           layering, determinism, cycle and missing-dependency errors
    ├── test_source_ownership.py           double owners, notebook check and SQL check agree
    ├── test_daily_snapshot.py             snapshot day, predicate, rerun replaces the day
    ├── test_incremental_snapshot.py       changed-row detection, rerun gives the same rows
    └── test_dimension_pipelines.py        pipeline structure: sequential, parallel, retries, gate
```

## Run the tests

From the repository root:

```
.venv\Scripts\python -m pytest samples/orchestration-dependency-layers/tests
```

The tests run on local PySpark. The cells marked `# fabric-only` (metadata database reads, `notebookutils`, Delta writes) are skipped locally; everything they call is tested.

## Not covered

- The dimension notebooks themselves and the fact build: the pipelines reference them, the sample does not build them.
- Spark tuning (moving row-count guards, caching wide plans) and timing measurements.
- Repairing stored rows with a key-only `MERGE`, and the incremental production-fact design.
- Rerunning an older day after later days exist: later change rows are not recomputed.
- A live run in Fabric: the pipeline JSON is checked for structure only.
