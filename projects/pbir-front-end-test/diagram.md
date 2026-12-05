# Front-end test: a PBIR report against its TMDL model

One run of `checks/front_end_test.py`. The static checks read the files in git; what files cannot prove goes into the test plan a person clicks through.

```mermaid
flowchart TD
    REPORT["rep_plant_output.Report<br/>PBIR: pages, visuals, buttons, bookmarks"]
    MODEL["sm_plant_output.SemanticModel<br/>TMDL: tables, columns, measures, hierarchies"]
    REPORT -- "definition.pbir byPath" --> MODEL

    subgraph RUN["python checks/front_end_test.py fabric/rep_plant_output.Report --plan test_plan.csv"]
        FIND{"1. model folder<br/>with tables?"}
        READM["2. tmdl_model.read_model"]
        READR["3. pbir_report.read_report"]
        CHECKS["4. six static checks<br/>field, matrix, level_key,<br/>button, bookmark, tab"]
        PRINT["5. print the findings<br/>check, page / visual, message"]
        PLAN["6. build the test plan<br/>tabs, buttons, matrix levels,<br/>slicers alone, pairs, all together"]
        CSV["7. test_plan.csv<br/>one row per case, empty result column"]
        ANY{"any finding?"}
        EXIT2(["exit 2: model not found"])
        EXIT1(["exit 1: fix the files, run again"])
        EXIT0(["exit 0: clean"])

        FIND -- no --> EXIT2
        FIND -- yes --> READM --> READR --> CHECKS --> PRINT --> PLAN --> CSV --> ANY
        ANY -- yes --> EXIT1
        ANY -- no --> EXIT0
    end

    REPORT --> FIND
    MODEL -.-> READM
    CSV --> PERSON["A person in the report editor<br/>live on the model: clicks each case,<br/>fills the result column"]
```
