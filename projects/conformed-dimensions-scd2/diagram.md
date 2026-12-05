# From two SAP source systems to a conformed Gold dimension

```mermaid
flowchart LR
    subgraph SRC["Silver (lh_silver): SAP tables with history"]
        A1["SYS_A KNA1 / T005"]
        B1["SYS_B KNA1 / T005"]
        T1["T005T country texts<br/>SYS_A + SYS_B, several languages"]
    end

    subgraph META["sqldb_meta"]
        CM["meta.column_map<br/>is_key = 'X'"]
        DQ["meta.dq_check<br/>3 registered checks per dimension"]
    end

    subgraph NB["Dimension notebook, a copy of nb_template_dimension"]
        G["Guard<br/>stops on placeholders"]
        S1["1. Code from the control table<br/>KUNNR, LAND1"]
        S2["2. SCD2 versions per system"]
        S3["3. SYS_A wins,<br/>SYS_B fills empty fields"]
        S4["4. Text: E > D > local<br/>time slices if history is asked"]
        S5["5. Links: key + code<br/>-1 not available, -2 not assigned"]
        S6["6. member_key, version_key,<br/>-1 / -2 rows"]
        S7["7. In-notebook DQ<br/>stop on structural failures"]
        G --> S1 --> S2 --> S3 --> S4 --> S5 --> S6 --> S7
    end

    LIB["nb_lib_dimensions<br/>shared function library<br/>(loaded with %run)"]

    subgraph GOLD["Gold (lh_gold)"]
        DC["dim_country"]
        DK["dim_customer<br/>CountryKey + LAND1"]
    end

    ENG["DQ engine<br/>after the load"]

    A1 --> S2
    B1 --> S2
    T1 --> S4
    CM --> S1
    LIB -. every step calls it .-> NB
    S7 --> DC
    S7 --> DK
    DC -- "country link (step 5)" --> S5
    DQ --> ENG
    DC --> ENG
    DK --> ENG
```

- The country dimension is built first; the customer dimension links to it in step 5.
- The same three structural rules run twice: inside the notebook during the load, and as registered checks after it.
