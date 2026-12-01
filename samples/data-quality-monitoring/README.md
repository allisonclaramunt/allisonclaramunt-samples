# Sample: data-quality checks that prove the result, not just the run

A self-contained sample of a pattern I use in Microsoft Fabric data platforms. All names and data are fictitious.

## Diagrams

![The architecture](diagrams/01_architecture.svg)

How the check rows, the check runner, the result tables, the monitoring model and the two logs fit together.

![One check run](diagrams/02_check_run.svg)

The daily pipeline's activities in execution order, what each notebook run does per check, and how any problem turns the run red.

![The check types](diagrams/03_check_types.svg)

The seven check types, what each one finds, the config it reads and the violation planted for it in the sample data.

The pictures are drawn by [diagrams/source/diagrams.py](diagrams/source/diagrams.py).

## What it shows

- **Checks as config rows.** `meta.dq_check` holds one row per check. The runner turns each row into a small check function, with one builder per check type and no big if/else.
- **Seven check types:**
  - not_null;
  - unique_key;
  - referential (the fact key exists in the dimension);
  - allowed_values;
  - freshness (maximum age in hours);
  - row_count_min;
  - reconciliation (Gold total against the source total per group, within a tolerance).
- **One result per check and run:**
  - check id, table and status pass / fail / error;
  - failed row count, sample keys and a measured value;
  - run id and run time.
- **A broken check becomes "error"** and the other checks still run. An error is never counted as zero failed rows.
- **A missing result is a failure.** After writing, the notebook reads back what was really written for the run and counts the checks with no result.
- **Freshness from the data's age.** The check reads the source extraction timestamp, never the Gold load time.
- **A red run when the data is wrong.** The daily pipeline refreshes the monitoring model and then fails if any check failed, errored or wrote no result. The run log is closed on both paths.
- **Side logs:** a table lineage helper used as a shared read helper, and an SCD2 permissions history with a view of changes.

See [diagram.md](diagram.md) for the flow.

## Files

| Path | What it is |
|---|---|
| `sql/01_meta_dq_check.sql` | Check table with per-type constraints, and 11 seed checks covering every type |
| `sql/02_meta_run_log.sql` | Run log with procedures to open and close a run, and a view of runs never closed |
| `sql/03_meta_lineage.sql` | Table lineage per run, and a view of each target's latest sources |
| `sql/04_permission_history.sql` | Permissions snapshot, SCD2 history, load procedure and change view |
| `fabric/nb_run_dq_checks.Notebook` | The check runner |
| `fabric/nb_log_lineage.Notebook` | The lineage helper |
| `fabric/pl_orchestrate_monitoring.DataPipeline` | Daily pipeline: log start, quality checks, freshness checks, model refresh, gate, log end |
| `fabric/sm_monitoring.SemanticModel` | Direct Lake model: `dq_result`, `dim_check`, `dim_date`; measures Checks Run, Checks Passed, Checks Failed, Pass Rate % |
| `data/lh_gold/*.csv`, `data/lh_bronze/*.csv` | Fake SAP-shaped tables with the planted violations below |
| `data/dq_check.csv` | The same 11 checks as the SQL seed |
| `tests/` | pytest on local Spark |

## Planted violations

The tests run with a fixed run time of 2026-11-28 06:00 UTC.

| Check | Planted in the data | Expected |
|---|---|---|
| 1 not_null `dim_customer.KUNNR` | one customer from SYS_B with a blank KUNNR | fail, 1 row |
| 2 not_null `fact_billing.VBELN` | none | pass |
| 3 unique_key `dim_customer` (KUNNR, source_system), current rows | customer 0000100023 has two current versions in SYS_A | fail, 2 rows |
| 4 unique_key `fact_billing` (VBELN, POSNR) | none | pass |
| 5 referential `fact_billing.KUNNR` to `dim_customer` | one billing row for customer 0000199999 | fail, 1 row |
| 6 allowed_values `fact_billing.FKART` in F2, G2, RE | one row with S1 | fail, 1 row |
| 7 freshness `dim_material`, 26 hours | extracted 104 hours before the run, although loaded into Gold half an hour before | fail |
| 8 freshness `fact_billing`, 26 hours | extracted 8 hours before the run | pass |
| 9 row_count_min `fact_billing`, 10 | 12 rows | pass |
| 10 row_count_min `fact_returns`, 1 | empty table | fail, short by 1 |
| 11 reconciliation `NETWR` by BUKRS, 0.5 % | company 1000 is 4.75 off (0.15 %, within tolerance); company 2000 misses 1250.00 | fail, 1 group (2000) |

## How to run the tests

From the repository root, with the Python 3.8 venv:

```
.venv\Scripts\python -m pytest samples/data-quality-monitoring/tests
```

What they cover:
- `test_dq_check_types.py`:
  - each check type finds exactly the planted violations, and clean data passes every type;
  - blanks count as missing;
  - freshness uses the data's age, not the refresh time;
  - reconciliation within the tolerance passes, and a group missing on one side fails.
- `test_dq_runner.py`:
  - broken checks (missing table, misspelt type, missing column, bad config value) become "error" and the rest still run;
  - result shape, the summary and the "no result = problem" rule;
  - group selection, and the check dimension grain.
- `test_monitoring_lineage.py`: lineage rows, de-duplication and role validation.

Cells marked `# fabric-only` (reading the metadata database, OneLake reads and writes, the notebook exit value) are skipped locally.

## Not covered

- **Not in the sample:**
  - alert routing (mail or chat per stage);
  - a report file;
  - a stored failing-rows table beyond the sample keys;
  - a rule catalogue shared by many checks;
  - the extraction log that separates "checked" from "changed".
- **Not run locally:** the pipeline and the semantic model are definitions only. The SQL scripts target a Fabric SQL database and are not run by the tests.
- **Schedule:** the daily schedule is set on the pipeline item in the workspace; it is not part of `pipeline-content.json`.
