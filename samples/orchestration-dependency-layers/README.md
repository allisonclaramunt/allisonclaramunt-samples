# Sample: dependency-layered dimension load and idempotent snapshots

Base dimensions load in the order their dependencies demand, bad config stops the run early, and a snapshot rerun never adds a day twice.

A self-contained sample of a pattern I use in Microsoft Fabric data platforms. All names and data are fictitious.

## 1 At a glance

![At a glance](diagrams/00_at_a_glance.svg)

- **Layers from config.** Dimension dependencies live in the metadata database. A notebook turns them into ordered layers; the same config always gives the same plan.
- **Parallel inside, sequential between.** The parent pipeline walks the layers one after another. A child pipeline runs the notebooks of one layer in parallel, with a bounded batch and retries.
- **Snapshots that add one day.** The daily snapshot is written with a Delta `replaceWhere` on the snapshot date, so a rerun replaces that day. The incremental snapshot stores only new, changed and gone keys instead of rewriting history.
- The same flow as one Mermaid diagram: [diagram.md](diagram.md).

## 2 Architecture

![Layers](diagrams/01_layers.svg)

- **Layer rule:** a layer holds only dimensions whose dependencies sit in earlier layers. A dimension sits one layer after the last dimension it needs.
- **The plan:** `nb_plan_layers` reads `meta.v_dimension_dependency` and `meta.source_table_owner`, runs the checks, and writes `{"layers": [{"layer": 1, "items": [...]}, ...]}` to `Files/orchestration/dimension_layers.json` in `lh_gold`.
- **The seed config** gives four layers; `dim_customer_group_legacy` is switched off and not planned.
- **Deployment:** [deploy/parameter.yml](deploy/parameter.yml) is the fabric-cicd find/replace for the `lh_gold` id per environment.

## 3 How a run works

![Pipeline run](diagrams/02_pipeline_run.svg)

![Snapshot](diagrams/03_snapshot.svg)

- **Steps 1 to 4:** `pl_load_dimensions` runs `nb_plan_layers`; a Lookup reads the plan file; a sequential ForEach runs one child pipeline per layer, and the child runs each item's notebook (`@item().notebook_id`) in parallel.
- **No fact build on half-built dimensions:** a failed child sets `layer_failed`; later iterations skip their layer, and the gate after the loop fails the run before the fact build.
- **Snapshot run:** the snapshot notebook reads one day of SAP stock (MARD fields), takes the day from the data, and writes both snapshots with `replaceWhere` on that day.
- **Rerun:** a rerun replaces that day; every other day stays as it is.

## 4 Data model and configuration

![Data model](diagrams/04_data_model.svg)

- **[Dimensions and dependencies](sql/01_meta_dimension_dependency.sql):** `meta.dimension`, `meta.dimension_dependency`, the planner view and a missing-dependency check query.
- **`depends_on` has no foreign key.** A dependency must point at an *active* dimension, which a foreign key cannot express. The planner checks it, and the SQL script has the same check as a query.
- **[One owner per source table](sql/02_meta_source_owner.sql):** a config table and a check query list tables with more than one active owning pipeline; an enforcement step follows once the check is clean.
- **Snapshot tables:** `lh_gold.snapshot.stock_daily` holds every row of every day; `lh_gold.snapshot.stock_changes` holds only the rows that changed.

## 5 Key logic

![Layering rounds](diagrams/07_layering_rounds.svg)

![Plan checks](diagrams/08_plan_checks.svg)

- **Clear stops before any load.** The planner refuses to run on a missing dependency, a dependency cycle (with its path), or a source table owned by two pipelines.
- **Changes are measured against the state before the day.** That is why a rerun of the same day finds the same rows, even after the first run has written them.
- **`replaceWhere` rather than `MERGE` for the change rows.** A corrected rerun also removes rows that the first run wrote and the rerun no longer finds.
- **An empty source batch is refused,** otherwise the incremental snapshot would mark every key as gone. **Writes are local-checkable:** `table_after_replace_where` mirrors what Delta leaves after the write, so the tests can prove a rerun changes nothing.

## 6 Folder map

![Folder map](diagrams/05_folder_map.svg)

- **Fabric items:** [nb_plan_layers](fabric/nb_plan_layers.Notebook/notebook-content.py), [nb_write_snapshot](fabric/nb_write_snapshot.Notebook/notebook-content.py), [pl_load_dimensions](fabric/pl_load_dimensions.DataPipeline/pipeline-content.json) and [pl_load_dimension_layer](fabric/pl_load_dimension_layer.DataPipeline/pipeline-content.json).
- **Fake data:** small SAP-shaped CSV files in [data/](data/); the tests read them.
- **Diagrams:** drawn by [diagrams/source/diagrams.py](diagrams/source/diagrams.py) with the shared toolkit in [tools/diagrams](../../tools/diagrams/README.md).

## 7 How it is tested

![Tests](diagrams/06_tests.svg)

- **Local PySpark:** the cells marked `# fabric-only` (metadata database reads, `notebookutils`, Delta writes) are skipped locally; everything they call is tested.
- **Run** from the repository root:

```
.venv\Scripts\python -m pytest samples/orchestration-dependency-layers/tests
```

## 8 What it does not cover

- The dimension notebooks themselves and the fact build: the pipelines reference them, the sample does not build them.
- Spark tuning (moving row-count guards, caching wide plans) and timing measurements.
- Repairing stored rows with a key-only `MERGE`, and the incremental production-fact design.
- Rerunning an older day after later days exist: later change rows are not recomputed.
- A live run in Fabric: the pipeline JSON is checked for structure only.
