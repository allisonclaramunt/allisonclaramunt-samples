# How to read this portfolio

Every folder under `projects/` rebuilds one pattern from data platforms I designed and delivered for clients. My client code and data are confidential, so I rewrote each pattern from scratch: the logic and the design are mine, while every name, number and row of data here is invented.

## The names you will see, and what they stand for

| In this repo | What it stands for in my projects |
|---|---|
| `lh_bronze`, `lh_silver`, `lh_gold` | The three lakehouses of a medallion architecture: raw data as it arrives, cleaned and renamed data, and business-ready facts and dimensions |
| `sqldb_meta`, schema `meta` | The metadata database that holds the **control tables**: rows that tell the pipelines what to load, from where, how and when. Adding a table or a file means adding a row, not writing new code. That is what "metadata-driven" means here |
| `meta.load_table`, `meta.column_map`, `meta.file_registry`, `meta.dq_check`, `meta.run_log` | The main control tables: tables to load, column names per table, files to ingest, data-quality checks, and the log of every run |
| `nb_...`, `pl_...`, `sm_...` | Notebooks, pipelines and semantic models, named after what they do (for example `nb_ingest_file`) |
| `SYS_A`, `SYS_B` | The **two SAP source systems** the platforms combine. `SYS_A` wins when both hold a value; `SYS_B` fills the gaps |
| `1000`, `2000`, `PL01`, Contoso, Fabrikam, Northwind | Invented company codes, plants and companies |
| KNA1, MARA, AFRU, KUNNR, MATNR ... | Real, public SAP table and field names, kept so SAP readers recognise the data |

## What every project contains

| Folder | What you find there |
|---|---|
| `README.md` | Start here: which real work it comes from, a diagram of the architecture, how a run works, the key logic, the tests and the limits |
| `diagrams/` | The diagrams the README shows |
| `fabric/` | Fabric items (notebooks, pipelines, semantic models) in the git format Fabric itself writes, so they can be imported into a workspace |
| `sql/` | T-SQL that creates the control tables and fills them with example rows |
| `data/` | Small invented CSV files shaped like SAP tables |
| `tests/` | Tests that run the notebook logic on a laptop, without Fabric |

## How the code is written

- **Small named functions,** one job each, with a short example in the docstring, so the tests can call them one by one.
- **Fabric-only cells are marked** with `# fabric-only` (reading or writing lakehouse tables). The tests skip them and run everything else locally.
- **Test data looks like real SAP data:** blank strings instead of NULL, `'X'` flags, leading zeros, several languages, rows from both SAP systems, and edge cases on purpose (an empty table, duplicates, a code that exists in one system only).
- **Tests check results,** not only that the code ran.

## Running the tests

From the repository root, with a Python 3.8 virtual environment holding pyspark 3.5.3, pandas, pytest and openpyxl:

```
python tools/run_all_tests.py                 # every project, each in its own process
python -m pytest projects/<name>/tests         # one project
```

Python 3.8 because local PySpark 3.5 crashes on Python 3.12 under Windows.
