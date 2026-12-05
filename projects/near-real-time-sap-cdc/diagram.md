# Intraday cycle: SAP change data capture to the report

One run of `pl_cycle_intraday`, every 12 minutes. Each layer asks "did my input change?" before it spends compute; the last step closes the run green or red.

```mermaid
flowchart TD
    SAP["SAP tables<br/>AFRU, AFKO, AFPO, AFVC, AFVV, CRHD"]
    CDC["Change data capture<br/>one extraction and one change log per table"]
    BRONZE[("Bronze: mirrored database<br/>Delta tables, upsert by key")]
    TARGETS[("Targets workbook<br/>landed raw in lh_bronze")]

    SAP --> CDC --> BRONZE

    subgraph CYCLE["pl_cycle_intraday (every 12 minutes)"]
        LKP["1. lkp_cycle_tables<br/>tables of the load group<br/>from meta.load_table"]
        VER["2. nb_read_bronze_versions<br/>latest Delta version per table<br/>pure Python, no Spark"]
        GATE1{"3. Silver gate, per table<br/>Bronze version > version consumed?"}
        SILVER["nb_refresh_silver_view<br/>refresh the rename-only view"]
        SKIP1["log: skipped<br/>or failed if the log is unreadable"]
        GATE2{"4. Gold gate<br/>Silver changed since<br/>the last Gold refresh?"}
        GOLD["nb_refresh_gold_workcentre<br/>day x plant x work centre"]
        SKIP2["log: skipped"]
        HEALTH{"5. Cycle health<br/>every expected object reported,<br/>none failed?"}
        GREEN(["Run succeeded"])
        RED(["Run failed: names each table and its reason"])

        LKP --> VER --> GATE1
        GATE1 -- yes --> SILVER
        GATE1 -- no --> SKIP1
        SILVER --> GATE2
        SKIP1 --> GATE2
        GATE2 -- yes --> GOLD
        GATE2 -- no --> SKIP2
        GOLD --> HEALTH
        SKIP2 --> HEALTH
        HEALTH -- yes --> GREEN
        HEALTH -- no --> RED
    end

    BRONZE -. "Delta log read" .-> VER
    BRONZE -- "shortcut, no copy" --> SV[("Silver: lh_silver<br/>one materialized lake view per table")]
    SILVER -. refreshes .-> SV
    SV --> GF[("Gold: lh_gold<br/>gold.fact_workcentre_day")]
    TARGETS --> GF
    GOLD -. rebuilds .-> GF
    GF -- "Direct Lake" --> SM["sm_production_hours<br/>Actual Hours, Planned Hours, Actual vs Plan %"]
    SM --> REPORT["Production hours report<br/>with a Data as of stamp"]

    LOG[("meta.run_log<br/>one row per object per cycle")]
    SILVER -. refreshed / failed .-> LOG
    SKIP1 -.-> LOG
    GOLD -. refreshed / skipped / failed .-> LOG
    SKIP2 -.-> LOG
    LOG -. read by .-> HEALTH
    LOG -. read by .-> FRESH["Freshness views: delivery cadence<br/>median, max, windows over 20 minutes"]
    CRUN[("meta.cycle_run<br/>one row per run: started, ended, status")]
    LOG -. Gold rows with data_as_of .-> SLA["SLA views, T-SQL only<br/>latency on moved cycles = the SLA;<br/>data age and failed cycles next to it"]
    CRUN -. failed or never finished .-> SLA
```
