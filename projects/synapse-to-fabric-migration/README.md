# Synapse to Fabric migration toolkit, plus multi-tenant Graph ingestion

A small Azure Synapse workload moved to Microsoft Fabric with plain-Python tools, and Microsoft Graph data for several tenants loaded into one Bronze table, scoped to one tenant per run and per read.

From my work: rebuilt from a Synapse to Microsoft Fabric migration I delivered, and from the multi-tenant Microsoft Graph ingestion I led for an AI agent platform.

Client code and data are confidential, so every name, number and row here is invented.

A small Azure Synapse workload (three pipelines, two Spark notebooks, a dedicated SQL pool) is moved to Microsoft Fabric with plain-Python tools: an inventory that grades every object, converters for pipelines and notebooks that list what they cannot convert, a T-SQL compatibility check for the dedicated pool, and a parity check that compares the old and new outputs. The second half of the project loads Microsoft Graph data for several tenants into one Bronze table, with every row stamped with its tenant and every read scoped to one granted tenant.

## 1 At a glance

![Current vs target](diagrams/01_current_vs_target.svg)

- **Each Synapse item has one Fabric target**, and one tool or a person makes the change.
- **Pipelines and notebooks are converted by code**; the dedicated-pool T-SQL is checked by `tsql_compat.py` and rewritten by hand; the Spark pool, linked services and the workspace are set up per stage.
- **Same-workspace references use logicalIds**; the IDs that differ per stage are placeholders, bound by [target/deploy/parameter.yml](target/deploy/parameter.yml) (fabric-cicd find/replace: lakehouse, warehouse and workspace ids, connections and the Key Vault URL per stage).

## 2 Architecture

![Architecture](diagrams/07_architecture.svg)

- **`pl_daily_sales` is the parent:** run date, then `pl_copy_erp_to_raw` per ERP table (Copy into the raw container, which `lh_bronze/Files/raw` reaches through a OneLake shortcut), then `pl_transform_tables`, then the load procedure on `wh_sales`.
- **`wh_sales` reads `lh_silver` directly** by cross-database queries (`lh_silver.dbo.kna1`, `lh_silver.dbo.sales_items`), so the external table and the staging write of the Synapse version are no longer needed.
- **`pl_ingest_graph`** runs `nb_ingest_graph` once per active tenant of `meta.graph_tenant`, a control table (control tables are rows in a metadata database that tell the pipelines what to do), 4 in parallel, into `lh_bronze.graph_users`; people read it through `dbo.v_graph_users`.

## 3 How a run works

![Migration steps](diagrams/02_migration_steps.svg)

- **One wave at a time:** inventory, convert, compatibility review, deploy to DEV, then a parallel run with `parity.py` on the extracts until parity is clean for 5 runs.
- **Waves:** 1 platform and tables, 2 ingestion and Spark, 3 serving SQL and the orchestrating pipeline, which is cut over last, together with its schedule.
- **Cutover and rollback:** schedules move to Fabric and Synapse is paused, not deleted; until the wave's exit criteria are met, rollback turns the Fabric schedules off and the Synapse ones on again. Waves with entry and exit criteria, risks: [migration/migration_plan.md](migration/migration_plan.md).

![Tenant-scoped ingestion](diagrams/03_tenant_scoped_ingestion.svg)

- **One tenant per run.** A run holds one tenant's token (app key from Key Vault), one tenant's rows and one tenant's write.
- **Paging.** `fetch_all_pages` follows `@odata.nextLink` to the last page and stops with an error when a link repeats or a page limit is passed. HTTP sits behind `http_get_json`, which retries on 429 / 503 / 504; the paging code receives a `get_json(url)` function, so the tests pass a stub.
- **Write.** Before the write, `assert_single_tenant` fails the run if any row carries another tenant. The Delta write replaces only `tenant_id = '<tenant>'`, and the tenant code is checked against `^[a-z][a-z0-9_]{1,30}$`, so the condition cannot be widened.
- **Read.** People read `dbo.v_graph_users`, which returns a row only when `dbo.tenant_access` grants the caller that row's tenant; they get no rights on the tables. From Python, `tenant_scope.scoped_query` builds a parameterized query for one granted tenant and refuses any other with `CrossTenantError`.

Running the tools, from the project folder, with the repository's Python 3.8 venv:

```
cd projects\synapse-to-fabric-migration
..\..\.venv\Scripts\python migration\inventory.py            # migration\inventory.csv
..\..\.venv\Scripts\python migration\convert_pipeline.py     # target\fabric\*.DataPipeline + review_pipelines.csv
..\..\.venv\Scripts\python migration\convert_notebook.py     # target\fabric\*.Notebook + review_notebooks.csv
..\..\.venv\Scripts\python migration\tsql_compat.py current\sqlpool      # 41 findings, exit code 1
..\..\.venv\Scripts\python migration\tsql_compat.py target\warehouse     # no finding
..\..\.venv\Scripts\python migration\parity.py               # the planted difference, exit code 1
```

## 4 Data model and control tables

![Data model](diagrams/04_data_model.svg)

- **Inventory.** Every object of the export becomes one row of [inventory.csv](migration/inventory.csv): object, type, complexity Low / Medium / High with the reason, target item, wave. Pipelines and notebooks are graded by running the converters in memory: no review line is Low, only checks or small edits is Medium, anything to rebuild is High. SQL objects are graded by `tsql_compat.py` in the same way.
- **Mapping.** [migration/mapping.json](migration/mapping.json) says what each Synapse name becomes: logicalIds, connection placeholders, the Warehouse, OneLake roots, SQL object targets. Its GUIDs are all-zero placeholders.
- **Graph tables.** `meta.graph_tenant` holds three tenants (Contoso, Fabrikam active; Northwind not yet). Rows are flattened: nested objects become `parent_child` columns, lists stay JSON text, `@odata.*` annotations are dropped and every value is text (Bronze stays raw). `tenant_id`, `_resource` and `_page_no` are stamped on every row.

## 5 Key logic

![Conversion rules](diagrams/08_conversion_rules.svg)

- **Pipelines.** `SynapseNotebook` becomes `TridentNotebook` and `ExecutePipeline` becomes `InvokePipeline` (`operationType` `InvokeFabricPipeline`), both with the target's logicalId and an all-zero workspace id. The SQL pool procedure runs on the Warehouse. The Copy datasets are inlined, and each linked service becomes a connection placeholder. An activity type it does not know becomes a `Fail` activity with the same name and dependencies, so the pipeline imports and a run stops loudly at that point.
- **Notebooks.** `mssparkutils` becomes `notebookutils`; the data-lake roots become OneLake roots from the mapping; `%%sql` cells become Spark SQL cells. `%%configure`, `%run`, `%pip`, `getSecret` with a linked service, `TokenLibrary` and the `synapsesql` connector are kept and listed for review; the Synapse-only APIs, such as the connector line, also get a `# MANUAL REVIEW:` comment. Cells that touch Fabric start with `# fabric-only`, as in the other samples.
- **What stays manual.** `target/fabric` is the raw converter output, and the tests check that it stays so. The review lists name the changes a person makes next, in a second commit. For this workload they are the session sizing of one activity, the `%%configure` cell, and the `synapsesql` write, which goes because `wh_sales` reads `lh_silver.dbo.sales_items` directly.

![T-SQL rules and parity](diagrams/09_tsql_and_parity.svg)

- **T-SQL.** `tsql_compat.py` flags dedicated-pool features that Fabric Warehouse does not support or handles differently, each with a suggested rewrite. The T-SQL is rewritten by hand into [target/warehouse](target/warehouse) (tables, a plain view instead of the materialized view, the load procedure), and `tsql_compat.py` must report nothing on it.
- **Parity.** Old vs new on CSV extracts: row counts, sums per key column, checksums, classified row differences. Values are normalized first: `84.3000` = `84.3`, a midnight time = the date, outer blanks ignored, codes keep their leading zeros. Surrogate keys (Kimball's meaningless keys) and load times are left out.
- **The planted difference.** In the fake data, the only difference is the planted one: `net_value` of order `4500000107` item `000020`. The sum check points to the same customer.

## 6 Folder map

![Folder map](diagrams/05_folder_map.svg)

- **[current/](current/) is the Synapse workspace export to migrate:** a fictitious workload written for this project. The ARM template holds the workspace, the dedicated SQL pool `sqldw_sales`, the Spark pool `sp_medium` and the linked services `ls_azure_sql_erp` and `ls_adls_lake`, with every stage value as a parameter. The pool T-SQL has an external table over the raw Parquet, `DISTRIBUTION = HASH / ROUND_ROBIN / REPLICATE`, `CLUSTERED COLUMNSTORE INDEX`, `IDENTITY`, a materialized view, and a load procedure with CTAS and the PDW request views.
- **[migration/](migration/) holds the tools and what they write; [target/](target/) is what Fabric gets:** the converter output in Fabric git format, unchanged (3 DataPipelines, 2 Notebooks), the hand-written Warehouse T-SQL for `wh_sales`, and the deployment parameters.
- **[graph-ingestion/](graph-ingestion/)** holds the second half; **[data/](data/)** the fake data: old (Synapse) and new (Fabric) extracts of `fact_sales` and `dim_customer` with one planted difference, and fake Graph `users` pages (two pages for Contoso, linked by `@odata.nextLink`, one for Fabrikam).

## 7 How it is tested

![Tests](diagrams/06_tests.svg)

- **pytest, pure Python** (no Spark session): seven modules, each with its fake data or fixture.
- **The committed outputs are checked:** `inventory.csv` is current, and `target/fabric` equals the converter output; every converted item passes `tools/fabric_items.py` `check_item`.
- **No network:** Graph is played by a stub that serves the pages in `data/graph/`.

Tests, from the repository root:

```
.venv\Scripts\python -m pytest projects/synapse-to-fabric-migration/tests tools/test_fabric_items.py
```

## Kimball's framework in this project

The design follows Kimball and Ross, *The Data Warehouse Toolkit*, 3rd edition (Wiley, 2013). Each row names the technique, where this project applies it and the passage it rests on. All the book references of the portfolio are in [KIMBALL_REFERENCES.md](../../KIMBALL_REFERENCES.md).

| Technique | Where in this project | The Data Warehouse Toolkit (3rd ed.) |
|---|---|---|
| Version migration (ETL subsystem 26) | One wave at a time: DEV, a parallel run, then cutover; `target/deploy/parameter.yml` binds the IDs per stage, and rollback switches the schedules back to Synapse | Ch. 19, p. 488: "...control the process and back out a migration if needed." |
| Surrogate key generator (ETL subsystem 10) | `dbo.usp_load_fact_sales` gives each new customer the next integer key (current maximum plus `ROW_NUMBER`); `parity.py` leaves these keys out, because they carry no meaning | Ch. 19, p. 469: "...generate a meaningless key, typically an integer, to serve as the primary key..." |
| Surrogate key pipeline (ETL subsystem 14) | The fact load swaps each customer number for its `customer_key` by a lookup in `dim_customer` | Ch. 19, p. 475 |
| Transaction fact table | `fact_sales`: one row per order item | Ch. 2, p. 43 |
| Aggregate fact table | `dbo.v_customer_sales`: monthly sales per customer, a plain view in place of the materialized view | Ch. 2, p. 45 |
| Security system (ETL subsystem 32) | `dbo.v_graph_users` returns a row only for a tenant granted to the caller, people get no rights on the tables, and `scoped_query` refuses any other tenant | Ch. 19, p. 492: authorized access to all data, by individual and role |

## 8 What it does not cover

- **A real Synapse workspace, and data movement.** The export in `current/` is written by hand for this project. It is not exported from a live workspace, and no tool here calls Azure or Fabric. Loading the history of the dedicated pool into the Warehouse, and copying the raw container, are left out: the plan relies on the ERP extract and a OneLake shortcut.
- **Every Synapse feature.** The converters cover the activity types and notebook features this workload uses, plus a few common ones (data flows, Spark job definitions, triggers, integration runtimes and serverless SQL are not converted). The T-SQL rules are a list of the usual cases, not a parser. They reflect the Fabric Warehouse limits at the time of writing, so check the current documentation. The Synapse trigger and the Fabric schedule are part of the cutover steps, not of the converted items.
- **Running the T-SQL, the pipelines and the Graph calls.** The tests check the logic and the item format only. The token request and the Delta write sit in `# fabric-only` cells.
- **Row-level security in the Warehouse, and what comes after.** The scoped view plus `DENY` on the tables is the pattern shown here; a security policy with a predicate function would also work, but it is not built. Report repointing, capacity sizing, and the decommissioning of Synapse after the last wave are left out.
