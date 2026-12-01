# Sample: Synapse to Fabric migration, plus multi-tenant Graph ingestion

A self-contained sample of a pattern I use in Microsoft Fabric data platforms. All names and data are fictitious. The 'current' Synapse environment is a simulation built for this sample.

A small Azure Synapse workload (three pipelines, two Spark notebooks, a dedicated SQL pool) is moved to Microsoft Fabric with plain-Python tools: an inventory that grades every object, converters for pipelines and notebooks that list what they cannot convert, a T-SQL compatibility check for the dedicated pool, and a parity check that compares the old and new outputs. The second half of the sample loads Microsoft Graph data for several tenants into one Bronze table, with every row stamped with its tenant and every read scoped to one granted tenant.

## Diagrams

![Current vs target](diagrams/01_current_vs_target.svg)

What each Synapse item becomes in Fabric, and which tool does the change.

![Migration steps](diagrams/02_migration_steps.svg)

The steps of one wave in execution order, the parity decision, and the rollback path after the cutover.

![Tenant-scoped ingestion](diagrams/03_tenant_scoped_ingestion.svg)

One run of `pl_ingest_graph` per tenant: token, paging, flattening, the single-tenant check before the write, and the scoped read.

## What is in the folder

| Path | What it is |
|---|---|
| [current/](current/) | **The simulated Synapse workspace export** (the system being migrated). Nothing here is real |
| [current/arm/synapse_workspace.json](current/arm/synapse_workspace.json) | ARM template: workspace, dedicated SQL pool `sqldw_sales`, Spark pool `sp_medium`, linked services `ls_azure_sql_erp` and `ls_adls_lake`; every stage value is a parameter |
| [current/pipelines/](current/pipelines/) | `pl_copy_erp_to_raw` (Copy, Azure SQL to ADLS), `pl_transform_tables` (ForEach over tables with a SynapseNotebook), `pl_daily_sales` (parent: ExecutePipeline twice, then a SQL pool stored procedure) |
| [current/datasets/](current/datasets/) | The two datasets the Copy activity uses (Fabric pipelines have no datasets; the converter inlines them) |
| [current/notebooks/](current/notebooks/) | `nb_clean_erp_table` and `nb_build_sales_items` (.ipynb) with `mssparkutils`, `abfss://` paths, `%%configure`, `%%sql` and the Synapse Spark connector |
| [current/sqlpool/](current/sqlpool/) | Dedicated-pool T-SQL: external table over the raw Parquet, tables with `DISTRIBUTION = HASH / ROUND_ROBIN / REPLICATE`, `CLUSTERED COLUMNSTORE INDEX`, `IDENTITY`, a materialized view, a load procedure with CTAS and the PDW request views |
| [migration/mapping.json](migration/mapping.json) | What each Synapse name becomes: logicalIds, connection placeholders, the Warehouse, OneLake roots, SQL object targets |
| [migration/inventory.py](migration/inventory.py) | Writes [inventory.csv](migration/inventory.csv): object, type, complexity Low / Medium / High with the reason, target item, wave |
| [migration/convert_pipeline.py](migration/convert_pipeline.py) | Synapse pipeline JSON to Fabric DataPipeline items; writes [review_pipelines.csv](migration/review_pipelines.csv) |
| [migration/convert_notebook.py](migration/convert_notebook.py) | .ipynb to Fabric `notebook-content.py`; writes [review_notebooks.csv](migration/review_notebooks.csv) |
| [migration/tsql_compat.py](migration/tsql_compat.py) | Flags dedicated-pool features that Fabric Warehouse does not support or handles differently, each with a suggested rewrite |
| [migration/parity.py](migration/parity.py) | Old vs new on CSV extracts: row counts, sums per key column, checksums, classified row differences |
| [migration/migration_plan.md](migration/migration_plan.md) | Waves with entry and exit criteria, parallel run, cutover, rollback, risks |
| [target/fabric/](target/fabric/) | The converter output in Fabric git format, unchanged: 3 DataPipelines, 2 Notebooks |
| [target/warehouse/](target/warehouse/) | The T-SQL rewritten by hand for Fabric Warehouse `wh_sales`: tables, a plain view instead of the materialized view, the load procedure |
| [target/deploy/parameter.yml](target/deploy/parameter.yml) | fabric-cicd find/replace: lakehouse, warehouse and workspace ids, connections and the Key Vault URL per stage |
| [graph-ingestion/fabric/](graph-ingestion/fabric/) | `pl_ingest_graph` (Lookup of the active tenants, ForEach with one notebook run per tenant) and `nb_ingest_graph` |
| [graph-ingestion/tenant_scope.py](graph-ingestion/tenant_scope.py) | Tenant-scoped reads from Python: one granted tenant per query, as a parameter; anything else raises `CrossTenantError` |
| [graph-ingestion/sql/](graph-ingestion/sql/) | `meta.graph_tenant` with three tenants (Contoso, Fabrikam active; Northwind not yet); the view `dbo.v_graph_users` that returns only the caller's granted tenants |
| [data/parity/](data/parity/) | Old (Synapse) and new (Fabric) extracts of `fact_sales` and `dim_customer`, with one planted difference |
| [data/graph/](data/graph/) | Fake Graph `users` pages: two pages for Contoso (linked by `@odata.nextLink`), one for Fabrikam |
| [diagrams/](diagrams/) | The three SVGs and [source/diagrams.py](diagrams/source/diagrams.py), drawn with `tools/diagrams/svgkit.py` |
| [tests/](tests/) | pytest, pure Python (no Spark session) |

## How the migration tools work

- **Inventory.** Every object of the export becomes one row. Pipelines and notebooks are graded by running the converters in memory: no review line is Low, only checks or small edits is Medium, anything to rebuild is High. SQL objects are graded by `tsql_compat.py` in the same way. Waves: 1 platform and tables, 2 ingestion and Spark, 3 serving SQL and the orchestrating pipeline, which is cut over last.
- **Pipelines.** `SynapseNotebook` becomes `TridentNotebook` and `ExecutePipeline` becomes `InvokePipeline` (`operationType` `InvokeFabricPipeline`), both with the target's logicalId and an all-zero workspace id. The SQL pool procedure runs on the Warehouse. The Copy datasets are inlined, and each linked service becomes a connection placeholder. An activity type it does not know becomes a `Fail` activity with the same name and dependencies, so the pipeline imports and a run stops loudly at that point.
- **Notebooks.** `mssparkutils` becomes `notebookutils`; the data-lake roots become OneLake roots from the mapping; `%%sql` cells become Spark SQL cells. `%%configure`, `%run`, `%pip`, `getSecret` with a linked service, `TokenLibrary` and the `synapsesql` connector are kept and listed for review; the connector line also gets a `# MANUAL REVIEW:` comment. Cells that touch Fabric start with `# fabric-only`, as in the other samples.
- **What stays manual.** `target/fabric` is the raw converter output, and the tests check that it stays so. The review lists name the changes a person makes next, in a second commit. For this workload they are the session sizing of one activity, the `%%configure` cell, and the `synapsesql` write, which goes because `wh_sales` reads `lh_silver.dbo.sales_items` directly. The T-SQL is rewritten by hand into `target/warehouse`, and `tsql_compat.py` must report nothing on it.
- **Parity.** Values are normalized first: `84.3000` = `84.3`, a midnight time = the date, outer blanks ignored, codes keep their leading zeros. Surrogate keys and load times are left out. In the sample data, the only difference is the planted one: `net_value` of order `4500000107` item `000020`. The sum check points to the same customer.

## The Graph ingestion

- **One tenant per run.** `pl_ingest_graph` runs `nb_ingest_graph` once per active row of `meta.graph_tenant`. A run holds one tenant's token (app key from Key Vault), one tenant's rows and one tenant's write.
- **Paging.** `fetch_all_pages` follows `@odata.nextLink` to the last page. It stops with an error when a link repeats or a page limit is passed. HTTP sits behind `http_get_json`, which retries on 429 / 503 / 504; the paging code receives a `get_json(url)` function, so the tests pass a stub.
- **Rows.** Nested objects become `parent_child` columns, lists stay JSON text, `@odata.*` annotations are dropped and every value is text (Bronze stays raw). `tenant_id`, `_resource` and `_page_no` are stamped on every row.
- **Write.** Before the write, `assert_single_tenant` fails the run if any row carries another tenant. The Delta write replaces only `tenant_id = '<tenant>'`, and the tenant code is checked against `^[a-z][a-z0-9_]{1,30}$`, so the condition cannot be widened.
- **Read.** People read `dbo.v_graph_users`, which returns a row only when `dbo.tenant_access` grants the caller that row's tenant; they get no rights on the tables. From Python, `tenant_scope.scoped_query` builds a parameterized query for one granted tenant and refuses any other.

## Running the tools and the tests

From the sample folder, with the repository's Python 3.8 venv:

```
cd samples\synapse-to-fabric-migration
..\..\.venv\Scripts\python migration\inventory.py            # migration\inventory.csv
..\..\.venv\Scripts\python migration\convert_pipeline.py     # target\fabric\*.DataPipeline + review_pipelines.csv
..\..\.venv\Scripts\python migration\convert_notebook.py     # target\fabric\*.Notebook + review_notebooks.csv
..\..\.venv\Scripts\python migration\tsql_compat.py current\sqlpool      # 41 findings, exit code 1
..\..\.venv\Scripts\python migration\tsql_compat.py target\warehouse     # no finding
..\..\.venv\Scripts\python migration\parity.py               # the planted difference, exit code 1
```

Tests, from the repository root:

```
.venv\Scripts\python -m pytest samples/synapse-to-fabric-migration/tests tools/test_fabric_items.py
```

| Module | Covers |
|---|---|
| `test_mig_inventory.py` | Every object listed once, with the expected type, complexity and wave; reasons and targets; the committed `inventory.csv` is current |
| `test_mig_convert_pipeline.py` | SynapseNotebook, ExecutePipeline, SQL pool procedure and Copy mappings; session sizing, unknown activities, unmapped children and unresolved datasets go to review; `target/fabric` equals the converter output; every item passes `tools/fabric_items.py` `check_item` |
| `test_mig_convert_notebook.py` | Cell kinds, `mssparkutils`, OneLake paths, `# fabric-only` tags, magics, Synapse-only APIs flagged; committed notebooks equal the converter output and pass `check_item` |
| `test_mig_tsql_compat.py` | Every planted dedicated-pool feature flagged with a suggestion and the right line; comments, strings and look-alike names ignored; `target/warehouse` clean |
| `test_mig_parity.py` | The planted difference is the only one; format, row order and surrogate keys do not count; each kind of difference; exit codes |
| `test_mig_graph_ingestion.py` | Paging follows `nextLink` and stops on loops; every row carries its tenant; flattening; a foreign row stops the write; the replace condition takes tenant codes only; HTTP retry on 429 |
| `test_mig_tenant_scope.py` | Grants per user; one tenant per query, as a parameter; a cross-tenant read raises `CrossTenantError`; identifiers cannot carry SQL; the view filters on the caller |

## Not covered

- **A real Synapse workspace.** The export in `current/` is written by hand for this sample. It is not exported from a live workspace, and no tool here calls Azure or Fabric.
- **Data movement.** Loading the history of the dedicated pool into the Warehouse, and copying the raw container, are left out. The plan relies on the ERP extract and a OneLake shortcut.
- **Every Synapse feature.** The converters cover the activity types and notebook features this workload uses, plus a few common ones (data flows, Spark job definitions, triggers, integration runtimes and serverless SQL are not converted). The T-SQL rules are a list of the usual cases, not a parser. They reflect the Fabric Warehouse limits at the time of writing, so check the current documentation.
- **Schedules and triggers.** The Synapse trigger and the Fabric schedule are part of the cutover steps, not of the converted items.
- **Running the T-SQL, the pipelines and the Graph calls.** The tests check the logic and the item format only. The token request and the Delta write sit in `# fabric-only` cells.
- **Row-level security in the Warehouse.** The scoped view plus `DENY` on the tables is the pattern shown here. A security policy with a predicate function would also work, but it is not built.
- **Report repointing**, capacity sizing, and the decommissioning of Synapse after the last wave.
