# Near-real-time SAP data with a change gate at every layer

SAP production tables reach a Direct Lake report every 12 minutes, and each layer spends compute only when its input changed.

From my work: rebuilt from the near-real-time platform I designed and delivered for a European manufacturer, where supervisors moved from a nightly report to SAP shop-floor data on a 12-minute cycle, in production since September 2026.

Client code and data are confidential, so every name, number and row here is invented.

## 1 At a glance

![At a glance: SAP changes reach the report through a gate at every layer](diagrams/00_at_a_glance.svg)

- **A scheduled cycle.** SAP production tables arrive in Bronze through change data capture and a mirrored database. `pl_cycle_intraday` runs every 12 minutes and reads its tables from a driver table, so a new table is a control row (a row in the metadata database that tells the pipeline what to load), not a code change.
- **A change gate per layer.** Silver is refreshed only for the tables whose Bronze Delta version moved. Gold is rebuilt only when a Silver view changed since the last Gold refresh. A quiet cycle costs a lookup, not a Spark job.
- **Honest logging, one health gate.** Every object writes one row per cycle to `meta.run_log`: `refreshed`, `skipped` or `failed`, with the real reason. The last gate compares the objects that should have reported with those that did; a failed table, or one that never reported, turns the run red and names the table and the reason.
- **An SLA reading that costs almost nothing.** The 20-minute SLA is timed only on the cycles that carried new data, from small T-SQL views over the log tables of the metadata database: no Spark session, and the Gold data is never read. Data age and delivery cadence are shown next to it, never as the SLA, and failed cycles are listed on their own (section 5).
- [diagram.md](diagram.md) has the same flow as a Mermaid diagram; [diagrams/source/diagrams.py](diagrams/source/diagrams.py) draws the pictures.

## 2 Architecture

![Near-real-time SAP data: from change data capture to the report](diagrams/01_architecture.svg)

- **Bronze** is a mirrored database: one Delta table per SAP table (AFRU, AFKO, AFPO, AFVC, AFVV, CRHD), upsert by key, every source column. `lh_silver` reads it through shortcuts, with no copy.
- **Silver and Gold:** one materialized lake view per table in `lh_silver` that only renames columns; one Gold fact in `lh_gold` at day x plant x work centre, with actual hours from confirmations, planned hours from operations and target hours from a raw workbook landed in `lh_bronze`.
- **The model and the control tables:** `sm_production_hours` is a small Direct Lake model with one fact, two dimensions and three measures. `sqldb_meta` holds the driver table, the column map and the run log.

## 3 How a run works

![One run of pl_cycle_intraday](diagrams/02_cycle.svg)

- **Steps 1 to 8:** look up the tables, read their Bronze versions, run the Silver gate per table (ForEach + IfCondition, 4 tables at a time), run the Gold gate, read this run's log rows, check the cycle's health, and end with a `Fail` activity when it is unhealthy. One run at a time.
- **The run also keeps its own row** in `meta.cycle_run`: `sp_cycle_started` opens it before step 1 and `sp_cycle_ended` closes it with the health verdict before the last gate. The Gold log row is written through `meta.usp_log_gold_run`, which stamps it with `data_as_of` and `content_value` for the SLA reading.
- **The Bronze check needs no Spark.** `nb_read_bronze_versions` takes the latest commit version from the Delta log. Early history that aged out still gives the latest version; an unreadable log gives -1 and a `failed` row.
- **Failures are collected at the end, not fail-fast.** Each Silver branch logs its own failure, and the Gold gate and the health check run on `Completed`.

![Freshness: the windows between Gold refreshes](diagrams/03_freshness.svg)

- **Delivery cadence.** The median and max gap between Gold refreshes and the windows over 20 minutes come from T-SQL views over the last 24 hours and, for checking, from `freshness_summary` in Python. They show the rhythm of the cycle, not the age of the data and not the SLA: a skipped cycle is not a refresh, so a quiet night is one long window. The SLA itself is measured on latency (section 5).

## 4 Data model and control tables

![Data model: the driver table, the run log, the layers and the model](diagrams/04_data_model.svg)

- **`meta.load_table`** has one row per SAP table and Silver view: its status, its Bronze version and the version Silver consumed last. `load_type` INIT (full initial load) or INCREMENTAL (change log only) routes the extraction; `status` reports the last load (Running, Loaded, Error or NULL); only INIT + Running takes a table out of the cycle. The seed rows hold six SAP tables; CRHD waits for an initial load that has not started (INIT + NULL), so it still takes part.
- **`meta.column_map`** is the central rename list behind every Silver view; a view is generated from it only when it is missing.
- **`meta.run_log`** is append-only, in UTC, one row per object and cycle, written through `meta.usp_log_run`; `meta.usp_mark_silver_refreshed` also stores the version consumed. `meta.v_cycle_tables`, `meta.v_gold_gate` and the freshness views read them. On the Gold rows, `data_as_of` (the start of the cycle that brought the newest data) and `content_value` (a checksum of the fact: total hours) feed the SLA views.
- **`meta.cycle_run`** has one row per run of `pl_cycle_intraday`: `started_at`, `ended_at`, `status` (running, succeeded or failed) and the health message. A run that stops before its last step keeps `running` with no end time.
- **The model** joins `fact_workcentre_day` to `dim_date` on `production_day` and to `dim_work_centre` on `work_centre_key`; Actual vs Plan % is blank when nothing was planned.

## 5 Key logic

![The change gates: when a layer works, and when it only logs](diagrams/07_change_gate.svg)

- **A gate compares markers that only grow:** a Delta version for Silver, the time Silver last changed for Gold. Greater means changed; never processed means run; an unknown source state never spends compute, and the Gold notebook logs it as `failed` ("cannot tell") instead of skipping in silence. `refresh_with_logging` never raises: it always returns exactly one log row (`freshness_row`), which the pipeline writes.

![Gold: how actual, planned and target hours are computed](diagrams/08_gold_hours.svg)

- **Reversals and late postings.** A row whose AFRU.STZHL points to an earlier confirmation counts negative on its own posting date: on the same day the pair nets to zero; on a later day that day shows the negative hours. A confirmation entered days later (AFRU.ERSDA) counts on its posting date (AFRU.BUDAT).
- **Duplicates, units, plan and targets.** One row per AFRU.RUECK + AFRU.RMZHL, so a replayed package never counts twice. Actual hours use AFRU.ISM01 in the unit AFRU.ILE01; `H` and `MIN` become hours, an unknown unit is not summed. Planned hours are AFVV.VGW03 x AFVV.MGVRG / AFVV.BMSCH, a base quantity of 0 read as 1, on the scheduled start day (AFVV.FSAVD). Targets have one workbook column per weekday; a blank cell is "no target", shown as 0 hours.
- **Simplifications.** Gold is PySpark writing a Delta table, so the logic can be tested locally; a materialized lake view with the same logic works too. `operations.csv` stands in for the Silver join of AFKO, AFVC, AFVV and CRHD.

### Measuring the 20-minute SLA while spending almost no capacity

![The three SLA measures, the verdict and the failed cycles](diagrams/09_sla_measures.svg)

- **Three numbers get called "the SLA"; only one is.** I keep them apart in [05_sla_measures.sql](sql/05_sla_measures.sql):
  - **Pipeline latency = the SLA.** `data_as_of` to the time the row landed in Gold, counted **only on cycles where the data moved** (`data_as_of` or `content_value` differs from the previous Gold row). A cycle that found nothing new has no record whose journey could be timed. `meta.v_sla_pipeline_latency` flags each moved cycle over 20 minutes.
  - **Data age.** The same subtraction on every cycle (`meta.v_sla_data_age`): how far the fact is behind the shop floor. It grows on a quiet night by design, because nobody posted a confirmation; it is shown, never judged.
  - **Delivery cadence.** The windows between Gold refreshes (`meta.v_freshness_summary`, section 3): it proves the cycle keeps its rhythm, but a quiet night is one long window, so it is never quoted as the SLA.
- **The stamp that makes it possible.** After a refresh, the Gold notebook returns `content_value`; `meta.usp_log_gold_run` writes `data_as_of` = the start of this cycle when the content changed, and carries the previous values over when it did not, or when Gold was skipped. A refresh that rebuilt the same numbers therefore never counts as new data.
- **Failed cycles are reported on their own.** A cycle that stops before Gold writes no Gold row, so the Gold rows alone cannot show it. `meta.v_sla_failed_cycles` lists, from `meta.cycle_run`, every run closed as `failed` and every run still `running` 30 minutes after its start. `meta.v_sla_day_summary` gives one line per day: the verdict on latency only, with moved cycles, min and max latency, max data age and failed cycles next to it.
- **Almost no capacity.** Every view reads a few hundred small log rows in the metadata database with T-SQL. No Spark session starts and the fact is never scanned; the only extra work in the cycle is one aggregate over the freshly written Gold table, inside the notebook that already has it open.

![The fake evening, night and morning of the tests: data age against latency](diagrams/10_sla_timeline.svg)

- **Why the distinction matters.** On the test data, an evening shift, a night with no postings and a morning, data age passes 20 minutes on 41 cycles and peaks at 482 minutes, all of it a quiet night. Latency is measured on the 10 cycles that carried data: 9 land in 11 to 12 minutes and the one planted 23-minute cycle is the only breach.

## 6 Folder map

![Folder map: every folder and file, and when it is used](diagrams/05_folder_map.svg)

- **[fabric/](fabric/)** holds [pl_cycle_intraday](fabric/pl_cycle_intraday.DataPipeline/pipeline-content.json), the four notebooks ([nb_read_bronze_versions](fabric/nb_read_bronze_versions.Notebook/notebook-content.py), [nb_refresh_silver_view](fabric/nb_refresh_silver_view.Notebook/notebook-content.py), [nb_refresh_gold_workcentre](fabric/nb_refresh_gold_workcentre.Notebook/notebook-content.py), [nb_check_cycle_health](fabric/nb_check_cycle_health.Notebook/notebook-content.py)) and the model in TMDL ([sm_production_hours](fabric/sm_production_hours.SemanticModel/definition)).
- **[sql/](sql/)** holds the driver table and column map ([01](sql/01_meta_load_table.sql)), the run log, its procedures and the Gold gate view ([02](sql/02_meta_run_log.sql)), the freshness views ([03](sql/03_freshness_views.sql)), an example Silver view ([04](sql/04_silver_mlv.sql)) and the cycle log, the Gold stamp and the SLA views ([05](sql/05_sla_measures.sql)).
- **[sla/](sla/)** holds [sla_measures.py](sla/sla_measures.py): the logic of the SLA views in plain Python, so the tests can check it without a database.
- **[data/](data)** holds the test inputs: `afru.csv` (confirmations with reversals, a late posting and a duplicate), `operations.csv`, `targets.csv`, `column_map.csv`, `run_log_sample.csv` (12 cycles), and for the SLA `run_log_sla.csv` (the Gold rows of 52 cycles) with `cycle_run_sla.csv` (the cycle log of 54 runs).

## 7 How it is tested

![Tests: each module, what it proves and the fake data it uses](diagrams/06_tests.svg)

- **Run from the repository root** (Python 3.8 venv with pyspark, pandas, openpyxl, pytest):

  ```
  .venv\Scripts\python -m pytest projects/near-real-time-sap-cdc/tests
  ```

- **pytest on local Spark.** The notebooks are loaded with their `# fabric-only` cells skipped, and the CSV files are renamed the way Silver renames them.
- **Six modules:** the change gate and the Delta version reader, the cycle health, the Gold fact, the freshness statistics, the Silver view text against `04_silver_mlv.sql`, and the SLA measures.
- **The SLA module is pure Python** and needs no Spark: moved and not-moved cycles, a night with no postings that is not a breach, a 23-minute cycle that is one, a refresh with the same content, failed and never-finished cycles from the cycle log, and the stamp rule checked on every fake row.

## Kimball's framework in this project

The design follows Kimball and Ross, *The Data Warehouse Toolkit*, 3rd edition (Wiley, 2013). Each row names the technique, where this project applies it and the passage it rests on. All the book references of the portfolio are in [KIMBALL_REFERENCES.md](../../KIMBALL_REFERENCES.md).

| Technique | Where in this project | The Data Warehouse Toolkit (3rd ed.) |
|---|---|---|
| Real-time triage: intra-day delivery | A 12-minute micro-batch cycle, not instantaneous delivery: the report is minutes behind the shop floor by design, which is why data age is shown next to the SLA | Ch. 20, p. 521: "...updated many times per day but is not guaranteed to be the absolute current truth."; intra-day data as micro-batches: Ch. 20, p. 522 |
| Change data capture (ETL subsystem 2) | The SAP-side capture is outside this project (section 8); the change gates carry its goal through every layer: Silver refreshes only the tables whose Bronze Delta version moved, Gold only when a Silver view changed | Ch. 19, p. 451: "Isolate the changed source data to allow selective processing rather than a complete refresh."; filtering applied too late as a bottleneck: Ch. 19, p. 489 |
| Metadata-driven job scheduler (ETL subsystem 22) | `pl_cycle_intraday` runs every 12 minutes, reads its tables from `meta.load_table`, and the gates decide per table whether there is work to do | Ch. 19, p. 483: "It needs to recognize when a file or table is ready to be processed." |
| Workflow monitor (ETL subsystem 27) | `meta.run_log` and `meta.cycle_run` record every object and every run in a database; the health gate turns a run red, and the SLA views time the cycles that carried new data | Ch. 19, p. 489: "...the warehouse is being loaded on a consistently timely basis."; logging to a database rather than to text files: Ch. 19, p. 484 |
| Parallelizing (ETL subsystem 31) | The Silver gate runs 4 tables at a time in a ForEach | Ch. 19, p. 492 |

## 8 What it does not cover

- **The extraction:** the change data capture itself, the landing zone and Open Mirroring into Bronze.
- **A production-day cut-off** that moves night-shift confirmations to the previous day.
- **Around the model:** the targets file loader (see [metadata-driven-file-ingestion](../metadata-driven-file-ingestion/)), a "Data as of" stamp on the report, the two dimension tables behind the model, and the report itself.
- **Alerting on the SLA.** The views give the reading; sending it to a channel or an on-call rota is left out.
- **Running the T-SQL and the pipeline.** They are not executed by the tests; they show the shape.
