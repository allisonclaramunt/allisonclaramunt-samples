# Migration plan: Synapse workspace to Microsoft Fabric

A plan for the fictitious workload in `current/` (a simulation built for this sample). The objects, their complexity and their wave come from [inventory.csv](inventory.csv); the items a person still has to touch come from [review_pipelines.csv](review_pipelines.csv), [review_notebooks.csv](review_notebooks.csv) and `tsql_compat.py`.

## Principles

- **Move in waves, each one reversible.** A wave is finished only when its exit criteria hold; until then Synapse keeps running the same work.
- **Same inputs, two systems.** During a parallel run both systems read the same ERP extract; each writes to its own storage.
- **Proof, not opinion.** A wave leaves the parallel run only on clean parity results, never on "looks right".
- **Synapse is paused, not deleted.** Nothing is dropped until the last wave has passed its exit criteria.

## Waves

| Wave | Objects (inventory) | Entry criteria | Exit criteria |
|---|---|---|---|
| **1. Platform and tables** | Workspaces DEV / QA / PROD, `env_spark_medium`, the two connections, the OneLake shortcut `lh_bronze/Files/raw`, the Warehouse `wh_sales` and its tables (`target/warehouse/01_tables.sql`). The external objects (`eds_raw`, `eff_parquet`, `ext.kna1`) are dropped, not moved. | Inventory signed off; workspace and capacity per stage exist; the deployment identity can deploy to DEV. | `tsql_compat.py target/warehouse` reports nothing; the tables exist in DEV and QA; the shortcut lists the raw folders; every connection tested once. |
| **2. Ingestion and Spark** | `pl_copy_erp_to_raw`, `pl_transform_tables`, `nb_clean_erp_table`, `nb_build_sales_items`, the two datasets (inlined). | Wave 1 exited. Converter output deployed to DEV; every line of the review lists for these items closed (session sizing in the environment, the `synapsesql` write removed). | 5 consecutive daily runs in QA with no failure; `lh_silver` tables match the curated tables of Synapse on row counts and key sums. |
| **3. Serving SQL and orchestration** | `v_customer_sales` (was the materialized view), `usp_load_fact_sales`, `pl_daily_sales` with its schedule, the reports that read the pool. | Wave 2 exited. Procedure deployed to DEV and QA; the stored-procedure activity reaches `wh_sales`. | 5 consecutive clean parity runs (`parity.py`, no difference outside tolerance) on `fact_sales` and `dim_customer`; the reports read `wh_sales` in QA; cutover done; 10 clean PROD runs after cutover. |

## Per wave, in order

1. **Convert** with `convert_pipeline.py` and `convert_notebook.py`; commit the output unchanged, so the review is a visible diff.
2. **Close the review lines** in a second commit: each line of the review CSVs is fixed or answered.
3. **Deploy to DEV** with fabric-cicd and `target/deploy/parameter.yml`; then QA.
4. **Parallel run** in QA: both systems run daily on the same ERP extract.
5. **Parity**: export the old and new outputs of the same run date as CSV and run `parity.py`. A difference is fixed in step 2 and redeployed; the count of clean runs starts again.
6. **Cutover** (wave 3 for the whole workload; waves 1 and 2 have nothing a user sees).

## Parallel run

- **Where:** QA, for at least 5 daily runs per wave; PROD keeps running on Synapse.
- **Inputs:** both copy pipelines read the same ERP extract database (read only). The Fabric connections of DEV and QA point to their own storage account, so the two systems never write the same raw folder.
- **Same snapshot:** both runs start from the same `run_date`; the extract database is loaded once a night, before either run, so both read the same rows.
- **What is compared:** `fact_sales` (key `order_id` + `item_no`, sums of `quantity` and `net_value` per customer) and `dim_customer` (key `customer_id`; the surrogate key and the load time are left out, because each system numbers its own keys).
- **Classes of difference:** `missing_in_new`, `extra_in_new`, `value_changed` stop the wave; `rounding` within 0.01 is listed and accepted.

## Cutover (end of wave 3)

1. **Freeze:** no change to the Synapse workload from the day before.
2. **Last Synapse run** of the day completes; run `parity.py` one last time on it and the Fabric QA run of the same date.
3. **Disable** the Synapse trigger of `pl_daily_sales`.
4. **Switch** the PROD connections in `parameter.yml` to the production storage and extract database; deploy to PROD.
5. **Enable** the Fabric schedule of `pl_daily_sales` in PROD; watch the first run end to end.
6. **Repoint** the reports from `sqldw_sales` to `wh_sales`.
7. **Pause** the dedicated SQL pool and the Spark pool. Keep the Synapse workspace and its storage as they are.

## Rollback

- **When:** the first PROD runs fail and cannot be fixed the same day, or the data in `wh_sales` is found wrong.
- **How:** disable the Fabric schedule, resume the dedicated SQL pool, re-enable the Synapse trigger, point the reports back to `sqldw_sales`. Synapse still holds every table as of the cutover, so the next Synapse run catches up from the ERP extract.
- **What is lost:** nothing at the source. What Fabric wrote after the cutover is reloaded on the next attempt.
- **Window:** open until 10 clean PROD runs after the cutover. Only then is Synapse decommissioned (storage kept for the retention period).

## Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A dedicated-pool feature without an equivalent is missed (materialized view, external table, PDW views) | Medium | High | `tsql_compat.py` on every script; the rewritten scripts must report nothing; parity proves the result |
| The surrogate keys differ between the systems (IDENTITY gaps vs ROW_NUMBER) | High | Low | Parity compares business keys and leaves surrogate keys out; reports join on the key of the same system only |
| Both systems write the same raw folders during the parallel run | Medium | High | DEV and QA connections point to their own storage; PROD is switched at cutover only |
| Session sizing from Synapse does not fit the Fabric capacity | Medium | Medium | Review line per notebook activity; sizing set in `env_spark_medium` and tested in QA |
| The Synapse Spark connector write (`synapsesql`) stays in a converted notebook | Low | High | The converter marks it with `# MANUAL REVIEW`; wave 2 cannot start while a review line is open |
| Text in `NVARCHAR` columns changes when stored as `VARCHAR` (UTF-8) | Low | Medium | Parity compares every text column; a changed value stops the wave |
| The source changes between the two runs of a parallel-run day | Medium | Medium | Both runs read the nightly extract, loaded once before either run |
| Rollback is needed after the reports were repointed | Low | High | Synapse paused, not deleted; the report connection switch is scripted both ways |
