# Sample: near-real-time SAP data with a change gate at every layer

A self-contained sample of a pattern I use in Microsoft Fabric data platforms. All names and data are fictitious.

SAP production tables arrive in Bronze through change data capture and a mirrored database. A pipeline runs every 12 minutes. Each layer first asks "did my input change?": Silver is refreshed only for the tables whose Bronze version moved, and Gold is rebuilt only when Silver changed. Every object logs what it did, and one health gate at the end turns the run green or red.

## Diagrams

![Near-real-time SAP data: from change data capture to the report](diagrams/01_architecture.svg)

The layers from the SAP tables to the report, with the config database, the pipeline and the run log beside them.

![One run of pl_cycle_intraday](diagrams/02_cycle.svg)

The pipeline's steps in execution order: the Silver gate per table, the Gold gate, and the health gate that fails the run and names each table and its reason.

![Freshness: the windows between Gold refreshes](diagrams/03_freshness.svg)

What the run log records and how the median gap, the max gap and the windows over 20 minutes are computed, on the sample log.

The source of the diagrams is [diagrams/source/diagrams.py](diagrams/source/diagrams.py). [diagram.md](diagram.md) has the same flow as a Mermaid diagram.

## What the sample shows

- **A scheduled cycle** (`pl_cycle_intraday`, every 12 minutes) that reads its tables from a driver table, so a new table is a config row, not a code change.
- **A change gate per layer.** Silver is refreshed only for tables whose Bronze Delta version moved. Gold is rebuilt only when a Silver view changed since the last Gold refresh. A quiet cycle costs a lookup, not a Spark job.
- **A Gold fact** at day x plant x work centre: actual hours from confirmations (AFRU-shaped, reversals negative), planned hours from operations, target hours unpivoted from a raw workbook.
- **Honest logging.** Every object writes one row per cycle to `meta.run_log`: `refreshed`, `skipped` or `failed`, with the real reason.
- **One health gate closes the run.** It compares the objects that should have reported with those that did. A failed table, or one that never reported, turns the run red and names the table and the reason.
- **Freshness statistics.** Median and max gap between Gold refreshes and the windows over 20 minutes, in T-SQL views and, for checking, in Python.
- **A small Direct Lake model** with one fact, two dimensions and three measures.

## What is in the folder

| Path | What it is |
|---|---|
| [fabric/pl_cycle_intraday.DataPipeline](fabric/pl_cycle_intraday.DataPipeline/pipeline-content.json) | The cycle: lookup, Bronze version check, Silver gate per table (ForEach + IfCondition), Gold gate, cycle health and a `Fail` activity |
| [fabric/nb_read_bronze_versions.Notebook](fabric/nb_read_bronze_versions.Notebook/notebook-content.py) | Latest Delta version per mirrored table from its transaction log, pure Python |
| [fabric/nb_refresh_silver_view.Notebook](fabric/nb_refresh_silver_view.Notebook/notebook-content.py) | Creates a rename-only view from the column map when it is missing, then refreshes it |
| [fabric/nb_refresh_gold_workcentre.Notebook](fabric/nb_refresh_gold_workcentre.Notebook/notebook-content.py) | The change gate helper, the Gold logic and the log row |
| [fabric/nb_check_cycle_health.Notebook](fabric/nb_check_cycle_health.Notebook/notebook-content.py) | Cycle health and freshness statistics, pure Python |
| [fabric/sm_production_hours.SemanticModel](fabric/sm_production_hours.SemanticModel/definition) | Direct Lake model in TMDL: `fact_workcentre_day`, `dim_work_centre`, `dim_date` |
| [sql/01_meta_load_table.sql](sql/01_meta_load_table.sql) | Driver table with six SAP tables (load type INIT / INCREMENTAL, status), the column map table, the cycle lookup view |
| [sql/02_meta_run_log.sql](sql/02_meta_run_log.sql) | The run log, its two procedures, and the Gold gate view |
| [sql/03_freshness_views.sql](sql/03_freshness_views.sql) | Gaps between Gold refreshes, median / max, windows over 20 minutes |
| [sql/04_silver_mlv.sql](sql/04_silver_mlv.sql) | A Silver materialized lake view that only renames columns |
| [data/](data) | `afru.csv` (confirmations with reversals, a late posting and a duplicate), `operations.csv`, `targets.csv`, `column_map.csv`, `run_log_sample.csv` (12 cycles) |
| [diagrams/](diagrams) | The three diagrams above and the script that draws them |
| [tests/](tests) | pytest on local Spark |

## How the cycle works

| Part | Where |
|---|---|
| **Driver table:** one row per SAP table and Silver view, with its status, its Bronze version and the version Silver consumed last | `meta.load_table` in `01_meta_load_table.sql` |
| **Bronze check:** the latest commit version from the Delta log, no Spark. Early history that aged out still gives the latest version; an unreadable log gives -1 and a `failed` row | `nb_read_bronze_versions` |
| **Silver:** rename-only views from a central column map, generated only when missing | `04_silver_mlv.sql`, `nb_refresh_silver_view`, `meta.column_map` |
| **Gold gate:** Gold is rebuilt only when Silver changed | `meta.v_gold_gate` + `if_silver_changed` in the pipeline, and `has_input_changed` in the notebook |
| **Gold logic:** actual hours from confirmations, negative for reversals; planned hours; targets unpivoted | `build_workcentre_day` in `nb_refresh_gold_workcentre` |
| **Run log:** append-only, one row per object and cycle: refreshed, skipped or failed | `meta.run_log`, `freshness_row`, `refresh_with_logging` |
| **Cycle health:** expected objects against reported ones; one gate closes the run | `nb_check_cycle_health` + `if_cycle_unhealthy` + `fail_cycle_unhealthy` |
| **Failures collected at the end, not fail-fast:** each Silver branch logs its own failure, and the Gold gate and the health check run on `Completed` | `pl_cycle_intraday` |
| **"Within 20 minutes?" statistics** | `03_freshness_views.sql` and `freshness_summary` |

**Simplifications.** Gold is PySpark writing a Delta table, so the logic can be tested locally; a materialized lake view with the same logic works too. `operations.csv` stands in for the Silver join of AFKO, AFVC, AFVV and CRHD. Actual hours use AFRU.ISM01 in the unit AFRU.ILE01.

## Business rules in the Gold fact

- **Reversals.** A row whose AFRU.STZHL points to an earlier confirmation counts negative on its own posting date. Same day: the pair nets to zero. A later day: that day shows the negative hours.
- **Late postings.** A confirmation entered days later (AFRU.ERSDA) counts on its posting date (AFRU.BUDAT).
- **Duplicates.** One row per AFRU.RUECK + AFRU.RMZHL, so a replayed package never counts twice.
- **Units.** `H` and `MIN` are converted to hours; an unknown unit is not summed.
- **Planned hours.** AFVV.VGW03 x AFVV.MGVRG / AFVV.BMSCH, with a base quantity of 0 read as 1, on the scheduled start day (AFVV.FSAVD).
- **Targets.** One workbook column per weekday; a blank cell is "no target", shown as 0 hours.

## Tests

| Module | Covers |
|---|---|
| `test_nrt_change_gate.py` | The gate skips when nothing changed and runs when it did; a failure becomes a `failed` row with its reason; the Delta version reader |
| `test_nrt_cycle_health.py` | Red when a table failed or never reported, and the message names it; green on skips only |
| `test_nrt_gold_workcentre.py` | The Gold fact, reversals (same day and later day), late posting, duplicate, empty confirmations, targets unpivot |
| `test_nrt_freshness.py` | Median, max and windows over 20 minutes on `run_log_sample.csv` |
| `test_nrt_silver_definition.py` | The Silver view text equals `04_silver_mlv.sql`, built from the column map |

Run from the repository root (Python 3.8 venv with pyspark, pandas, openpyxl, pytest):

```
.venv\Scripts\python -m pytest samples/near-real-time-sap-cdc/tests
```

## Not covered

- **The extraction:** the change data capture itself, the landing zone and Open Mirroring into Bronze.
- **A production-day cut-off** that moves night-shift confirmations to the previous day.
- **The targets file loader** (see [metadata-driven-file-ingestion](../metadata-driven-file-ingestion/)) and a "Data as of" stamp on the report.
- **The two dimension tables** behind the model, and the report itself.
- **Running the T-SQL and the pipeline.** They are not executed by the tests; they show the shape.
