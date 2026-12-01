# Sample: near-real-time SAP data with a change gate at every layer

SAP production tables reach a Direct Lake report every 12 minutes, and each layer spends compute only when its input changed.

A self-contained sample of a pattern I use in Microsoft Fabric data platforms. All names and data are fictitious.

## 1 At a glance

![At a glance: SAP changes reach the report through a gate at every layer](diagrams/00_at_a_glance.svg)

- **A scheduled cycle.** SAP production tables arrive in Bronze through change data capture and a mirrored database. `pl_cycle_intraday` runs every 12 minutes and reads its tables from a driver table, so a new table is a config row, not a code change.
- **A change gate per layer.** Silver is refreshed only for the tables whose Bronze Delta version moved. Gold is rebuilt only when a Silver view changed since the last Gold refresh. A quiet cycle costs a lookup, not a Spark job.
- **Honest logging, one health gate.** Every object writes one row per cycle to `meta.run_log`: `refreshed`, `skipped` or `failed`, with the real reason. The last gate compares the objects that should have reported with those that did; a failed table, or one that never reported, turns the run red and names the table and the reason.
- [diagram.md](diagram.md) has the same flow as a Mermaid diagram; [diagrams/source/diagrams.py](diagrams/source/diagrams.py) draws the pictures.

## 2 Architecture

![Near-real-time SAP data: from change data capture to the report](diagrams/01_architecture.svg)

- **Bronze** is a mirrored database: one Delta table per SAP table (AFRU, AFKO, AFPO, AFVC, AFVV, CRHD), upsert by key, every source column. `lh_silver` reads it through shortcuts, with no copy.
- **Silver and Gold:** one materialized lake view per table in `lh_silver` that only renames columns; one Gold fact in `lh_gold` at day x plant x work centre, with actual hours from confirmations, planned hours from operations and target hours from a raw workbook landed in `lh_bronze`.
- **The model and the config:** `sm_production_hours` is a small Direct Lake model with one fact, two dimensions and three measures. `sqldb_meta` holds the driver table, the column map and the run log.

## 3 How a run works

![One run of pl_cycle_intraday](diagrams/02_cycle.svg)

- **Steps 1 to 8:** look up the tables, read their Bronze versions, run the Silver gate per table (ForEach + IfCondition, 4 tables at a time), run the Gold gate, read this run's log rows, check the cycle's health, and end with a `Fail` activity when it is unhealthy. One run at a time.
- **The Bronze check needs no Spark.** `nb_read_bronze_versions` takes the latest commit version from the Delta log. Early history that aged out still gives the latest version; an unreadable log gives -1 and a `failed` row.
- **Failures are collected at the end, not fail-fast.** Each Silver branch logs its own failure, and the Gold gate and the health check run on `Completed`.

![Freshness: the windows between Gold refreshes](diagrams/03_freshness.svg)

- **"Within 20 minutes?"** The median and max gap between Gold refreshes and the windows over 20 minutes come from T-SQL views over the last 24 hours and, for checking, from `freshness_summary` in Python. They measure the delivery window, not the age of the data; a skipped cycle is not a refresh, so read them over a working day.

## 4 Data model and configuration

![Data model: the driver table, the run log, the layers and the model](diagrams/04_data_model.svg)

- **`meta.load_table`** has one row per SAP table and Silver view: its status, its Bronze version and the version Silver consumed last. `load_type` INIT (full initial load) or INCREMENTAL (change log only) routes the extraction; `status` reports the last load (Running, Loaded, Error or NULL); only INIT + Running takes a table out of the cycle. The seed rows hold six SAP tables; CRHD waits for an initial load that has not started (INIT + NULL), so it still takes part.
- **`meta.column_map`** is the central rename list behind every Silver view; a view is generated from it only when it is missing.
- **`meta.run_log`** is append-only, in UTC, one row per object and cycle, written through `meta.usp_log_run`; `meta.usp_mark_silver_refreshed` also stores the version consumed. `meta.v_cycle_tables`, `meta.v_gold_gate` and the freshness views read them.
- **The model** joins `fact_workcentre_day` to `dim_date` on `production_day` and to `dim_work_centre` on `work_centre_key`; Actual vs Plan % is blank when nothing was planned.

## 5 Key logic

![The change gates: when a layer works, and when it only logs](diagrams/07_change_gate.svg)

- **A gate compares markers that only grow:** a Delta version for Silver, the time Silver last changed for Gold. Greater means changed; never processed means run; an unknown source state never spends compute, and the Gold notebook logs it as `failed` ("cannot tell") instead of skipping in silence. `refresh_with_logging` never raises: it always returns exactly one log row (`freshness_row`), which the pipeline writes.

![Gold: how actual, planned and target hours are computed](diagrams/08_gold_hours.svg)

- **Reversals and late postings.** A row whose AFRU.STZHL points to an earlier confirmation counts negative on its own posting date: on the same day the pair nets to zero; on a later day that day shows the negative hours. A confirmation entered days later (AFRU.ERSDA) counts on its posting date (AFRU.BUDAT).
- **Duplicates, units, plan and targets.** One row per AFRU.RUECK + AFRU.RMZHL, so a replayed package never counts twice. Actual hours use AFRU.ISM01 in the unit AFRU.ILE01; `H` and `MIN` become hours, an unknown unit is not summed. Planned hours are AFVV.VGW03 x AFVV.MGVRG / AFVV.BMSCH, a base quantity of 0 read as 1, on the scheduled start day (AFVV.FSAVD). Targets have one workbook column per weekday; a blank cell is "no target", shown as 0 hours.
- **Simplifications.** Gold is PySpark writing a Delta table, so the logic can be tested locally; a materialized lake view with the same logic works too. `operations.csv` stands in for the Silver join of AFKO, AFVC, AFVV and CRHD.

## 6 Folder map

![Folder map: every folder and file, and when it is used](diagrams/05_folder_map.svg)

- **[fabric/](fabric/)** holds [pl_cycle_intraday](fabric/pl_cycle_intraday.DataPipeline/pipeline-content.json), the four notebooks ([nb_read_bronze_versions](fabric/nb_read_bronze_versions.Notebook/notebook-content.py), [nb_refresh_silver_view](fabric/nb_refresh_silver_view.Notebook/notebook-content.py), [nb_refresh_gold_workcentre](fabric/nb_refresh_gold_workcentre.Notebook/notebook-content.py), [nb_check_cycle_health](fabric/nb_check_cycle_health.Notebook/notebook-content.py)) and the model in TMDL ([sm_production_hours](fabric/sm_production_hours.SemanticModel/definition)).
- **[sql/](sql/)** holds the driver table and column map ([01](sql/01_meta_load_table.sql)), the run log, its procedures and the Gold gate view ([02](sql/02_meta_run_log.sql)), the freshness views ([03](sql/03_freshness_views.sql)) and an example Silver view ([04](sql/04_silver_mlv.sql)).
- **[data/](data)** holds the test inputs: `afru.csv` (confirmations with reversals, a late posting and a duplicate), `operations.csv`, `targets.csv`, `column_map.csv` and `run_log_sample.csv` (12 cycles).

## 7 How it is tested

![Tests: each module, what it proves and the fake data it uses](diagrams/06_tests.svg)

- **Run from the repository root** (Python 3.8 venv with pyspark, pandas, openpyxl, pytest):

  ```
  .venv\Scripts\python -m pytest samples/near-real-time-sap-cdc/tests
  ```

- **pytest on local Spark.** The notebooks are loaded with their `# fabric-only` cells skipped, and the CSV files are renamed the way Silver renames them.
- **Five modules:** the change gate and the Delta version reader, the cycle health, the Gold fact, the freshness statistics, and the Silver view text against `04_silver_mlv.sql`.

## 8 What it does not cover

- **The extraction:** the change data capture itself, the landing zone and Open Mirroring into Bronze.
- **A production-day cut-off** that moves night-shift confirmations to the previous day.
- **Around the model:** the targets file loader (see [metadata-driven-file-ingestion](../metadata-driven-file-ingestion/)), a "Data as of" stamp on the report, the two dimension tables behind the model, and the report itself.
- **Running the T-SQL and the pipeline.** They are not executed by the tests; they show the shape.
