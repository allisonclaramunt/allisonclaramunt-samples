# Metadata-driven file ingestion

From my work: rebuilt from the metadata-driven file ingestion framework I built for a manufacturer's Fabric platform: business Excel files registered as rows in a metadata database and landed raw in Bronze by one pipeline and one reusable loader.

Client code and data are confidential, so every name, number and row here is invented.

Business Excel files land raw in Bronze through one pipeline and one notebook, driven only by control tables (rows in a metadata database that tell the pipelines what to do).

## 1 At a glance

![At a glance](diagrams/00_at_a_glance.svg)

- **Control rows decide, code stays.** Business Excel files (budget, forecast, sales targets, a price list) are registered as control rows. A new file is a new control row, not new code.
- **One pipeline, one loader.** `pl_load_files` loads the active files of a load group, 10 at a time, through one reusable notebook, `nb_load_file`, that lands each file raw in Bronze.
- **Safe to run again** (Kimball's recovery and restart). One bad file fails alone, and loading the same file twice never doubles its rows.
- The same flow as one Mermaid diagram: [diagram.md](diagram.md).

## 2 Architecture

![Architecture](diagrams/01_architecture.svg)

- **Control tables:** `sqldb_meta` holds the file registry, the load-group links, the orchestration view and the run log.
- **Schedules:** one per load group (planning, sales); each passes `load_group` to `pl_load_files`.
- **Files:** the workbooks sit in the `lh_bronze` Files area, `Files/business_files/<folder_path>` (a synced library). `files_root` is a notebook parameter.
- **Failures:** a failed file gets its own `meta.run_log` row, written by the pipeline. Silver / Gold (typing, unpivot, business rules) are not in this project.

## 3 How a run works

![Pipeline run](diagrams/02_pipeline_run.svg)

- **Steps 1 to 3:** the Lookup reads `meta.v_file_orchestration` for the group (2 retries); the ForEach runs `nb_load_file` once per file, 10 at a time (no retry, 1 hour timeout).
- **Steps 4a and 4b** run only for a failed file: `meta.usp_log_file_failure` writes its log row and the file joins the `failed_files` list. The other files go on.
- **Steps 5 and 6:** after every file had its turn, the run fails if any file failed, naming each one (error code `FILE_LOAD_FAILED`, details in `meta.run_log`).
- **Result:** the notebook returns one JSON line (status, file, tag, table, mode, rows, error). A failed file raises with that JSON, so the pipeline's failure branch logs it.

## 4 Data model and control tables

![Data model](diagrams/04_data_model.svg)

- **[meta.file_registry](sql/01_meta_file_registry.sql):** one row per file: file-name regex, folder, sheet, header row, target table, load mode (`REPLACE` / `FULL`), source-tag rule, active flag.
- **[meta.load_group_file](sql/02_meta_load_group_file.sql)** says which files belong to which load group; **[meta.v_file_orchestration](sql/03_v_file_orchestration.sql)** gives the active files of a group, the rows the pipeline reads. **[meta.run_log](sql/04_meta_run_log.sql)** records one row per failed file.
- **[Seed rows](sql/05_seed_file_registry.sql):** five fictitious files in two load groups (one registered but inactive); guarded, idempotent, explicit IDs, with a verification query.
- **[A new file](sql/06_register_new_file_example.sql):** two guarded rows, a check, and rollback by deactivation. Every Bronze table ends with the lineage columns `_source_file`, `_source_tag`, `_loaded_at`.

## 5 Key logic

![File pick](diagrams/07_file_pick.svg)

![Read as text](diagrams/08_read_as_text.svg)

![Reload modes](diagrams/03_reload_modes.svg)

- **Find the file:** list the registered folder, keep the `.xlsx` files whose name matches the regex (Excel lock files `~$...` are skipped), take the newest. The source tag is the rule's capture groups joined by `_` (`FY2026_Forecast_Q2.xlsx` with `^(FY\d{4})_Forecast_(Q[1-4])` gives `FY2026_Q2`); no rule means the file name without its extension.
- **Read raw:** every value as a string, blanks as `""`, from the registered header row. Only the column names change, to be Delta-safe (`Cost Center` becomes `Cost_Center`). Fully empty rows are dropped.
- **Write:** `REPLACE` deletes the rows of this source tag, then appends (a new column is merged into the schema). `FULL` overwrites the table. Any other mode fails before a file is read.
- **Testable:** the logic lives in plain functions; the folder listing, the Delta table class and the final run cell start with `# fabric-only`. The write goes through a small table object (`exists`, `delete`, `append`, `overwrite`): a Delta table in Fabric, an in-memory table in the tests, so the tests check the real delete condition and write sequence.

## 6 Folder map

![Folder map](diagrams/05_folder_map.svg)

- **Fabric items:** [pl_load_files](fabric/pl_load_files.DataPipeline/pipeline-content.json) and [nb_load_file](fabric/nb_load_file.Notebook/notebook-content.py); the control-table scripts are in [sql/](sql/).
- **No `data/` folder:** no Excel file is stored; [tests/conftest.py](tests/conftest.py) builds every workbook at test time.
- **Diagrams:** drawn by [diagrams/source/diagrams.py](diagrams/source/diagrams.py) with the shared toolkit in [tools/diagrams](../../tools/diagrams/README.md).

## 7 How it is tested

![Tests](diagrams/06_tests.svg)

- **Fake data at test time:** [tests/conftest.py](tests/conftest.py) writes small `.xlsx` files into a temporary folder for each test, for example two years of the same targets file, a next-year file with an extra column, a price list with title rows above its header, a workbook with a renamed sheet and a file that matches no pattern.
- **Local Spark:** pytest on local Spark; the workbooks are built with openpyxl.
- **Run** from the repository root (Python 3.8 venv with pyspark, pandas, openpyxl, pytest):

```
.venv\Scripts\python -m pytest projects/metadata-driven-file-ingestion/tests
```

## Kimball's framework in this project

The design follows Kimball and Ross, *The Data Warehouse Toolkit*, 3rd edition (Wiley, 2013). Each row names the technique, where this project applies it and the passage it rests on. All the book references of the portfolio are in [KIMBALL_REFERENCES.md](../../KIMBALL_REFERENCES.md).

| Technique | Where in this project | The Data Warehouse Toolkit (3rd ed.) |
|---|---|---|
| Metadata-driven job control (ETL subsystem 22) | One pipeline for every load group; each schedule passes `load_group`, and every file's folder, sheet, target and load mode come from control rows | Ch. 19, p. 483: "...through a single metadata-driven job control environment." |
| Extract system (ETL subsystem 3) | `nb_load_file` finds the newest workbook that matches the registered pattern and reads it from the registered header row; the book counts flat files among the sources an extract system handles | Ch. 19, p. 453 |
| Staging the extracted data | Bronze keeps each file raw: every value as text, only the column names made Delta-safe | Ch. 19, p. 447: "We recommend staging the data (writing it to disk) after each major activity..." |
| Recovery and restart (ETL subsystem 24) | `REPLACE` deletes the rows of the file's source tag and appends them again, so a rerun never doubles rows | Ch. 19, p. 487: back out what a run loaded, then load again |
| Lineage (ETL subsystem 29) | `_source_file`, `_source_tag` and `_loaded_at` on every Bronze row lead each row back to its file | Ch. 19, p. 490 |
| Parallelizing (ETL subsystem 31) | The ForEach loads 10 files at a time; one bad file fails alone | Ch. 19, p. 492 |

## 8 What it does not cover

- **Every matching file in one run.** The loader takes the newest match per run. An older year is reloaded when it is saved again (it becomes the newest).
- **Environment-specific folders.** `files_root` is a parameter; deriving it from the target environment is left out.
- **Data-quality checks after the load,** and a success row in the run log.
- **Atomic REPLACE.** Delete then append are two Delta commits. A reader between them sees the tag missing; a failed append is fixed by re-running, which is safe.
- **Running the T-SQL and the pipeline.** They are not executed by the tests; the pipeline loop is played by the `run_load_group` fixture.
- **Shaping** (unpivot, typing) in Silver / Gold.
