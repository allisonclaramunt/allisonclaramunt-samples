# Dimension load: layers in sequence, dimensions in parallel

```mermaid
flowchart TB
    CFG[("sqldb_meta<br/>meta.v_dimension_dependency<br/>meta.source_table_owner")]
    PLAN["1 nb_plan_layers<br/>ownership, missing and cycle checks<br/>topological sort"]
    LKP["2 Lookup<br/>Files/orchestration/dimension_layers.json"]

    CFG --> PLAN --> LKP --> L1

    subgraph LOOP ["3 ForEach layer, sequential (child pipeline pl_load_dimension_layer per layer)"]
        direction TB
        subgraph L1 ["Layer 1, parallel, batchCount 4"]
            direction LR
            C1[dim_country]
            C2[dim_currency]
            C3[dim_material_group]
            C4[dim_unit_of_measure]
        end
        subgraph L2 ["Layer 2, parallel"]
            direction LR
            D1[dim_company_code]
            D2[dim_material]
            D3[dim_plant]
            D4[dim_region]
        end
        subgraph L3 ["Layer 3, parallel"]
            direction LR
            E1[dim_customer]
            E2[dim_supplier]
            E3[dim_work_center]
        end
        subgraph L4 ["Layer 4"]
            F1[dim_production_order]
        end
        L1 -->|all succeeded| L2 -->|all succeeded| L3 -->|all succeeded| L4
    end

    L4 --> GATE{"4 Did a layer fail?"}
    GATE -->|no| FACT["5 Fact build"]
    GATE -->|yes| STOP["Fail activity<br/>later layers skipped, no fact build"]
```

- **Layers:** a dimension sits one layer after the last dimension it depends on.
- **Inside a layer:** notebooks run in parallel, at most `batchCount` at once, each with retries.
- **Between layers:** a layer starts only when the previous one succeeded; after a failure the remaining layers are skipped and the fact build does not start.
