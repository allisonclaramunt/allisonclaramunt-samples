# One tuning round: from a slow visual to a proven speed-up

The method behind every change in this project: time the query Power BI really sends, rewrite the slow measure beside the old one, prove the figures equal, and only then report the speed-up.

```mermaid
flowchart TD
    GOLD[("lh_gold<br/>facts and dimensions")]
    BANDNB["nb_build_change_bands<br/>band definitions as rows,<br/>checked: no gap, no overlap"]
    BANDS[("gold.dim_change_band")]
    MODEL["sm_inventory (import mode)<br/>slow measure '(before)' beside its fast twin"]
    PAGE["Inventory page<br/>matrix + two band slicers"]

    GOLD --> MODEL
    BANDNB --> BANDS --> MODEL
    MODEL --> PAGE

    subgraph ROUND["One tuning round"]
        REC["1. Performance Analyzer<br/>record, refresh, export JSON"]
        QUERY["2. The real query<br/>QueryText of the visual"]
        FIND["3. The slow measure<br/>one column at a time, lowest level"]
        TWIN["4. The fast twin<br/>same meaning, cheaper order of work"]
        BOTH["5. Real query on old and new<br/>same model, same moment, rows as CSV"]
        GUARD{"6. Same rows,<br/>same figures?"}
        NOCLAIM["No speed-up reported<br/>differences listed"]
        TIME["7. Time it<br/>several runs, same session, ranges"]
        LIVE(["8. Release and re-measure live<br/>at least N x faster"])

        REC --> QUERY --> FIND --> TWIN --> BOTH --> GUARD
        GUARD -- no --> NOCLAIM -.-> TWIN
        GUARD -- yes --> TIME --> LIVE
    end

    PAGE -.-> REC
```
