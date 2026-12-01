# Sample conventions

Every sample sits in its own folder `samples/<name>/`. The samples are written from scratch to show one pattern each, and each one runs on its own.

## Layout

```
samples/<name>/
├── README.md                    what the sample shows, its files, how to run the tests, what it leaves out
├── diagram.md                   one Mermaid diagram (GitHub renders it)
├── fabric/                      Fabric git format, as a workspace synced to git would store it
│   ├── nb_<name>.Notebook/      .platform + notebook-content.py
│   ├── pl_<name>.DataPipeline/  .platform + pipeline-content.json
│   └── sm_<name>.SemanticModel/ .platform + definition.pbism + definition/*.tmdl   (only if the sample needs a model)
├── sql/                         T-SQL for the metadata database: DDL first, then seed rows (NN_name.sql)
├── data/                        small fake CSV files shaped like SAP tables (tens of rows, never more than a few hundred)
└── tests/                       pytest; runs locally on PySpark (test_<topic>.py)
```

A sample can add folders of its own, such as `deploy/`, `checks/` or `pipelines/`.

## Names: generic and fictitious

| Thing | Use | Avoid |
|---|---|---|
| Lakehouses | `lh_bronze`, `lh_silver`, `lh_gold` | real lakehouse names |
| Metadata database | `sqldb_meta`, schema `meta` (`meta.load_table`, `meta.column_map`, `meta.file_registry`, `meta.dq_check`, `meta.run_log`) | real config table names |
| Notebooks / pipelines / models | `nb_<verb>_<thing>`, `pl_<verb>_<thing>`, `sm_<domain>` in lowercase snake case | real item names |
| Two SAP systems | `SYS_A` (wins) and `SYS_B` (fills gaps) | real system IDs |
| Companies, plants, people | `1000`, `2000`, `PL01`, "Contoso", "Fabrikam", "Northwind" | anything real |

Standard SAP table and field names are public and fine: KNA1, LFA1, MARA, AFRU, AFKO, EKKO, EKPO, KUNNR, LIFNR, MATNR, LAND1, SPRAS, and so on.

## Fabric git format

`.platform` (every item):

```json
{
  "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
  "metadata": { "type": "Notebook", "displayName": "nb_ingest_file" },
  "config": { "version": "2.0", "logicalId": "00000000-0000-0000-0000-0000000NN001" }
}
```

- `logicalId`: all zeros except the last block. Use a sample number plus a counter, for example `0000000NN001`, where NN is the sample number. Never a random GUID: the secret and ID scan only allows all-zero GUIDs.
- `type` is `Notebook`, `DataPipeline` or `SemanticModel`.

`notebook-content.py`:

```
# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {}
# META }

# MARKDOWN ********************

# # Title
# Short explanation in plain words.

# PARAMETERS CELL ********************

source_system = "SYS_A"

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

def build_customer_versions(df):
    """One small helper with one job. Example: ..."""
    ...

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
```

- An empty markdown line is `# ` with a trailing space.
- **Cells that touch Fabric** (reading or writing lakehouse tables, `notebookutils`, `spark.sql` against lakehouse names) start with the line `# fabric-only`. The local loader skips them.
- **All logic sits in plain functions** in normal cells, so the tests can import them.

`pipeline-content.json`: `{ "properties": { "parameters": {...}, "activities": [...] } }`, with activity types such as `Lookup`, `ForEach`, `TridentNotebook`, `ExecutePipeline`, `IfCondition`, `SqlServerStoredProcedure`. Connection references use the placeholder `"<connection-id>"`.

Semantic model: TMDL in `definition/` (`database.tmdl`, `model.tmdl`, `tables/<Table>.tmdl`, `relationships.tmdl`), and `definition.pbism` = `{ "version": "4.0", "settings": {} }`.

## Tests

- Run from the repository root: `.venv\Scripts\python tools\run_all_tests.py` for everything (each sample in its own process), or `.venv\Scripts\python -m pytest samples/<name>/tests` for one sample. The venv is Python 3.8, because local PySpark 3.5 crashes on Python 3.12 under Windows. It holds pyspark 3.5.3, pandas, pytest and openpyxl, and is not in git.
- **Write code that runs on Python 3.8:** no `match`, no `X | Y` type hints, no `list[str]` generics at runtime.
- Spark tests are slow to start. Keep one test module per topic and small DataFrames.
- The `spark` fixture comes from the root `conftest.py`: a local SparkSession, one per test run.
- `load_notebook(path)` (from `tools/notebook_loader.py`, exposed as a fixture) runs a notebook's code cells, skipping `# fabric-only` cells and Fabric magics, and returns a namespace with its functions: `nb = load_notebook(".../nb_dim_customer.Notebook")`, then `nb.build_customer_versions(df)`.
- Fake data looks like SAP:
  - blank strings rather than NULL;
  - `'X'` flags;
  - leading zeros (`0000100023`);
  - several languages (`SPRAS` D / E / ES);
  - rows from both SYS_A and SYS_B;
  - SCD2 versions.
- Edge cases on purpose: an empty table, duplicates, NULLs, a code that exists in one system only.
- Tests assert results. "It ran" is not a test.

## Code style

Easy to read for the reader:
- small named helpers, one job each;
- a short docstring with a tiny example;
- a short comment per step;
- no clever one-liners and no flags on existing functions.

## Content rules

- Fictitious names only: no real company, plant, person, ticket, workspace, server or item names. No real figures, row counts or amounts.
- No real IDs: GUIDs are all-zero placeholders, and connections use `"<connection-id>"`.
- Every `README.md` states plainly: "A self-contained sample of a pattern I use in Microsoft Fabric data platforms. All names and data are fictitious."
