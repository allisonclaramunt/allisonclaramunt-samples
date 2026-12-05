# Profitability refresh: cost fields picked by SAP field code, proven by a before/after reconciliation

One run of `pl_refresh_profitability`. The shared transformation runs once per SAP source system and finds every KPI field by the SAP field code at the end of the Silver column name, so a regenerated column map cannot drop a cost. The run ends green only when the reconciliation has first found its own planted faults and then finds nothing wrong with the change.

```mermaid
flowchart TD
    SAP["Two SAP source systems<br/>SYS_A: CE1OC01, SYS_B: CE1OC02<br/>CO-PA line items"]
    BRONZE[("Bronze<br/>every source column")]
    SILVER[("lh_silver<br/>rename only: long name + _SAP field<br/>from meta.column_map")]
    META[("sqldb_meta: control tables<br/>meta.load_table, meta.column_map,<br/>meta.kpi_field")]
    GOLD[("lh_gold<br/>gold.fact_profitability")]

    SAP --> BRONZE --> SILVER

    subgraph RUN["pl_refresh_profitability (one run at a time)"]
        L1["1. lkp_source_systems<br/>SAP systems and Silver tables"]
        L2["2. lkp_kpi_fields<br/>SAP fields of each KPI, with sign"]
        S1["3. nb_snapshot_before<br/>Gold fact before any change"]
        T["4. fe_source_systems<br/>4a. nb_transform_profitability per SAP system"]
        LOOKUP{"How many Silver columns<br/>end with _VVxxx?"}
        ZERO["0: warning, field not added"]
        ONE["1: added, empty = 0"]
        MANY["2+: error, the run stops"]
        R["5. nb_reconcile_after<br/>snapshot after"]
        SELF{"Self-test:<br/>five planted faults all found,<br/>real snapshot clean?"}
        CMP{"Before vs after:<br/>columns, rows, totals,<br/>formulas: 0 FAIL?"}
        GREEN(["Run succeeded"])
        RED(["6. fail_reconcile: run ends red"])

        L1 --> L2 --> S1 --> T --> LOOKUP
        LOOKUP -- 0 --> ZERO
        LOOKUP -- 1 --> ONE
        LOOKUP -- 2+ --> MANY
        ZERO --> R
        ONE --> R
        R --> SELF
        SELF -- yes --> CMP
        SELF -- no --> RED
        CMP -- yes --> GREEN
        CMP -- no --> RED
    end

    META -.-> L1
    META -.-> L2
    SILVER --> T
    T --> GOLD
    GOLD -.-> S1
    GOLD -.-> R
```
