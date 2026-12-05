# Data quality and pipeline monitoring: how the project fits together

```mermaid
flowchart LR
    subgraph META["sqldb_meta (schema meta)"]
        CHECKS["dq_check<br/>one row per check:<br/>type, workspace, lakehouse, table, rule"]
        RUNLOG["run_log<br/>Running / OK / Failed"]
        LINEAGE["table_lineage<br/>target, source, role, run"]
        PERMS["permission_history (SCD2)<br/>+ v_permission_changes"]
    end

    subgraph GOLD["lh_gold (and the source side in lh_bronze)"]
        TABLES["Gold tables<br/>fact_billing, dim_customer,<br/>dim_material, fact_returns"]
        SOURCE["lh_bronze.billing_totals<br/>source totals"]
        RESULTS["dq_result<br/>one row per check and run"]
        DIMCHECK["dim_check<br/>one row per check"]
    end

    PL["pl_orchestrate_monitoring<br/>daily"]
    RUNNER["nb_run_dq_checks<br/>1. control row to check function<br/>2. run, catch errors<br/>3. store results<br/>4. read back, count problems"]
    LINEAGENB["nb_log_lineage<br/>read_with_lineage"]
    MODEL["sm_monitoring<br/>Checks Failed, Pass Rate %"]
    REPORT["Monitoring report"]
    GATE{"problem_count > 0?"}
    FAIL["Fail the run<br/>(red, not green)"]

    PL -- "1. log start" --> RUNLOG
    PL -- "2. quality, 3. freshness" --> RUNNER
    CHECKS --> RUNNER
    TABLES --> RUNNER
    SOURCE -- "reconciliation" --> RUNNER
    RUNNER --> RESULTS
    RUNNER --> DIMCHECK
    RESULTS --> MODEL
    DIMCHECK --> MODEL
    PL -- "4. refresh" --> MODEL
    MODEL --> REPORT
    PL -- "5. gate" --> GATE
    GATE -- "yes" --> FAIL
    GATE -- "no / yes: 6. log end" --> RUNLOG
    LINEAGENB -- "build notebooks read through it" --> LINEAGE
```

- **Steps 1 to 6** are the pipeline's activities in order. The run log is closed on both paths, so a failed run never stays "Running".
- **The gate** counts failed checks, errors and checks that wrote no result. Any of them turns the run red after the model has been refreshed, so the report already shows the failures.
- **Side logs:** table lineage is written by the shared read helper; the permissions history is loaded from each scan into SCD2 versions.
