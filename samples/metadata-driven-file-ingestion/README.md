# Sample: metadata-driven file ingestion

A self-contained sample of a pattern I use in Microsoft Fabric data platforms. All names and data are fictitious.

Business Excel files (budget, forecast, sales targets, a price list) are registered as rows in a config database. One pipeline loads the active files of a load group, 10 at a time, through one reusable notebook that lands each file raw in Bronze. A new file is a new config row, not new code.

See [diagram.md](diagram.md) for the flow.

## Diagrams

![Architecture](diagrams/01_architecture.svg)

The config rows decide which files a load group loads; the pipeline runs the loader once per file, the loader lands each file raw in Bronze, and a failed file gets its own log row.

![Pipeline run](diagrams/02_pipeline_run.svg)

One run of `pl_load_files`, step by step: a failed file is logged and remembered while the others go on, and the run fails at the end, naming every failed file.

![Reload modes](diagrams/03_reload_modes.svg)

`REPLACE` swaps only the rows of the file's own source tag and `FULL` overwrites the table, so loading the same file twice never doubles its rows.

The diagrams are drawn by [diagrams/source/diagrams.py](diagrams/source/diagrams.py) with the shared toolkit in [tools/diagrams](../../tools/diagrams/README.md).

## What is in the folder

| Path | What it is |
|---|---|
| [sql/01_meta_file_registry.sql](sql/01_meta_file_registry.sql) | `meta.file_registry`: one row per file. File-name regex, folder, sheet, header row, target table, load mode (`REPLACE` / `FULL`), source-tag rule, active flag |
| [sql/02_meta_load_group_file.sql](sql/02_meta_load_group_file.sql) | `meta.load_group_file`: which files belong to which load group |
| [sql/03_v_file_orchestration.sql](sql/03_v_file_orchestration.sql) | `meta.v_file_orchestration`: the active files of a group, the rows the pipeline reads |
| [sql/04_meta_run_log.sql](sql/04_meta_run_log.sql) | `meta.run_log` and `meta.usp_log_file_failure`: one log row per failed file |
| [sql/05_seed_file_registry.sql](sql/05_seed_file_registry.sql) | Five fictitious files in two load groups (one registered but inactive). Guarded, idempotent, explicit IDs, verification query |
| [sql/06_register_new_file_example.sql](sql/06_register_new_file_example.sql) | Onboarding a new file: two guarded rows, a check, rollback by deactivation |
| [fabric/pl_load_files.DataPipeline](fabric/pl_load_files.DataPipeline/pipeline-content.json) | Parameter `load_group`; Lookup on the view; ForEach (batchCount 10) running `nb_load_file`; on failure a stored-procedure log row and the file added to a list; a final step that fails the run and names the failed files |
| [fabric/nb_load_file.Notebook](fabric/nb_load_file.Notebook/notebook-content.py) | The loader: newest matching file, sheet read as text, lineage columns, REPLACE or FULL, JSON result |
| [diagrams/](diagrams/) | The three diagrams above and the script that draws them |
| [tests/](tests/) | pytest on local Spark; the workbooks are built at test time with openpyxl |

There is no `data/` folder: no Excel file is stored. [tests/conftest.py](tests/conftest.py) writes small `.xlsx` files into a temporary folder for each test, for example two years of the same targets file, a next-year file with an extra column, a price list with title rows above its header, a workbook with a renamed sheet and a file that matches no pattern.

## How the loader works

1. **Find the file.** List the registered folder, keep the `.xlsx` files whose name matches the regex (Excel lock files `~$...` are skipped), take the newest.
2. **Source tag.** The source-tag rule is a regex on the file name; its capture groups, joined by `_`, form the tag (`FY2026_Forecast_Q2.xlsx` with `^(FY\d{4})_Forecast_(Q[1-4])` gives `FY2026_Q2`). No rule means the file name without its extension.
3. **Read raw.** The sheet is read with every value as a string, blanks as `""`, from the registered header row. Only the column names change, to be Delta-safe (`Cost Center` becomes `Cost_Center`). Fully empty rows are dropped.
4. **Lineage.** `_source_file`, `_source_tag`, `_loaded_at` are added at the end.
5. **Write.** `REPLACE` deletes the rows of this source tag, then appends (a new column is merged into the schema). `FULL` overwrites the table. Any other mode fails before a file is read.
6. **Result.** A JSON line: status, file, tag, table, mode, rows, error. A failed file raises with that JSON, so the pipeline's failure branch logs it.

The logic lives in plain functions. The lakehouse folder listing, the Delta table class and the final run cell start with `# fabric-only`. The write goes through a small table object (`exists`, `delete`, `append`, `overwrite`): a Delta table in Fabric, an in-memory table in the tests. So the tests check the real delete condition and write sequence.

## Tests

| Module | Covers |
|---|---|
| `test_file_pattern_matching.py` | The newest matching file is picked; copies, other names, other types and lock files are ignored; no match raises; source tags per rule |
| `test_excel_read_as_text.py` | Every column is a string; leading zeros and blanks survive; header row below title lines; Delta-safe names in sheet order; lineage columns |
| `test_replace_and_full_writes.py` | Loading the same file twice gives no duplicates; a corrected file replaces only its own rows; two years side by side, with an extra column next year; FULL replaces everything; an unknown mode writes nothing |
| `test_load_group_run.py` | A renamed sheet or a missing file fails alone while the rest of the group loads; JSON results; a new registry row loads a new file with no code change; the test registry matches the seed script |

Run from the repository root (Python 3.8 venv with pyspark, pandas, openpyxl, pytest):

```
.venv\Scripts\python -m pytest samples/metadata-driven-file-ingestion/tests
```

## Not covered

- **Every matching file in one run.** The loader takes the newest match per run. An older year is reloaded when it is saved again (it becomes the newest).
- **Environment-specific folders.** `files_root` is a parameter; deriving it from the target environment is left out.
- **Data-quality checks after the load,** and a success row in the run log.
- **Atomic REPLACE.** Delete then append are two Delta commits. A reader between them sees the tag missing; a failed append is fixed by re-running, which is safe.
- **Running the T-SQL and the pipeline.** They are not executed by the tests; the pipeline loop is played by the `run_load_group` fixture.
- **Shaping** (unpivot, typing) in Silver / Gold.
