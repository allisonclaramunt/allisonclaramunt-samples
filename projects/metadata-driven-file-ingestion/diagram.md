# Metadata-driven file ingestion: flow

```mermaid
flowchart LR
    schedule["Schedule<br/>passes load_group<br/>(planning, sales, ...)"]

    subgraph meta["sqldb_meta (control tables)"]
        registry["meta.file_registry<br/>pattern, sheet, header row,<br/>target table, load mode, tag rule"]
        link["meta.load_group_file<br/>file to load group"]
        view["meta.v_file_orchestration<br/>active files of a group"]
        runlog["meta.run_log<br/>one row per failed file"]
        registry --> view
        link --> view
    end

    subgraph pipeline["pl_load_files (parameter load_group)"]
        lookup["1. Lookup<br/>files of the group"]
        foreach["2. ForEach<br/>10 files in parallel"]
        check["3. Any file failed?<br/>fail the run, list the files"]
        lookup --> foreach --> check
    end

    files["Excel files<br/>lh_bronze Files area<br/>(synced library)"]
    loader["nb_load_file<br/>newest match, all columns as text,<br/>lineage columns, REPLACE or FULL"]
    bronze[("lh_bronze Delta tables<br/>raw, one per registered file")]
    later["Silver / Gold<br/>typing, unpivot"]

    schedule --> lookup
    view -- "rows of the group" --> lookup
    foreach -- "one row per iteration" --> loader
    files --> loader
    loader -- "REPLACE: delete tag, append<br/>FULL: overwrite" --> bronze
    bronze --> later
    loader -. "on failure:<br/>meta.usp_log_file_failure" .-> runlog
```

- **Control rows decide, code stays.** A new file is one row in `meta.file_registry` plus one in `meta.load_group_file`.
- **One bad file fails alone.** Its iteration logs to `meta.run_log`; the other iterations carry on. Step 3 then fails the run and names the failed files.
