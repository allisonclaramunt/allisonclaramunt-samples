# Sample: platform standards, a linter, a shared-code fix and reviews

A self-contained sample of a pattern I use in Microsoft Fabric data platforms. All names and data are fictitious.

A Fabric platform shared by several data products gets one written set of rules. The rules that a machine can check run in a linter on every change; the rest are checked in a review with a fixed checklist. When a review finds a defect in shared code, the fix is additive and the rule gets sharper.

See [diagram.md](diagram.md) for the flow as a Mermaid chart, and the diagrams below.

## Diagrams

![Governance loop](diagrams/01_governance_loop.svg)

The written rules are checked by the linter and by a reviewer; a defect in shared code becomes an additive fix and a sharper rule.

![Linter run](diagrams/02_linter_run.svg)

What one run of `tools/lint_platform.py` does with a workspace export: six checks in order, one example finding each, then the exit code.

![Review example](diagrams/03_review_example.svg)

The column-map fix: before it, a table registered only in the intraday driver got no map rows; after it, both drivers are read and only missing rows are added.

## What is in the folder

| Path | What it is |
|---|---|
| [standards/architecture_rules.md](standards/architecture_rules.md) | 28 rules in 8 areas (layers, naming, keys and members, history, config and metadata, quality, orchestration, deployment). Each rule: ID, rule, why, check (`automated` or `review`) |
| [tools/lint_platform.py](tools/lint_platform.py) | The linter: reads a workspace export (Fabric git items plus a config CSV export) and reports findings as `rule ID file:line message` |
| [fixtures/workspace_clean/](fixtures/workspace_clean/) | A tiny export with no findings: two notebooks, a pipeline, a semantic model, three config CSVs |
| [fixtures/workspace_bad/](fixtures/workspace_bad/) | The same export with one or two planted violations of each automated rule |
| [sql/00_meta_tables.sql](sql/00_meta_tables.sql) | The metadata tables the column-mapping procedure uses: two driver tables, the source column catalogue, the column map |
| [sql/sp_build_column_map_before.sql](sql/sp_build_column_map_before.sql) | The shared column-mapping procedure before the fix: tables from the batch driver only |
| [sql/sp_build_column_map_fixed.sql](sql/sp_build_column_map_fixed.sql) | After the fix: the union of the batch and intraday drivers; insert-only; a database guard; a dry run inside a rolled-back transaction |
| [sql/column_map.py](sql/column_map.py) | The procedure's logic in Python, before and after, so the tests can compare the two |
| [reviews/review_checklist.md](reviews/review_checklist.md) | How a notebook or pipeline is reviewed: writers and schedules, concurrency, grain and keys, parity, failure handling, shared assets, readability |
| [reviews/example_review.md](reviews/example_review.md) | A fictitious review of a calendar overwritten nightly by two pipelines, with evidence, impact and the fix asked per finding |
| [tests/](tests/) | pytest, pure Python (no Spark) |

## How the linter works

Each automated rule is one function, run by `lint_workspace`:

| Rule | Function | What it flags |
|---|---|---|
| NAM-01 | `check_item_names` | A folder name without its type prefix (`nb_`, `pl_`, `sm_`, `lh_`), not lowercase snake case, or without a verb and a thing for notebooks and pipelines; a `displayName` that differs from the folder name |
| DEP-01 | `check_hardcoded_ids` | Any GUID in an item file that is not an all-zero placeholder (`00000000-0000-0000-0000-…`). The config export is not scanned: environment IDs belong there |
| LAY-04 | `check_calculated_columns` | A TMDL `column <name> = <expression>` line. Measures and source columns pass |
| LAY-01 | `check_bronze_row_filters` | A load-config row with a row filter, active or not |
| DQ-01 | `check_gold_dq_coverage` | An active Gold table with no active check in `dq_check.csv` |
| CFG-02 | `check_source_owners` | A source table (per source system) with no owner pipeline, or with more than one |

Run it from this folder (exit code 1 when there are findings):

```
..\..\.venv\Scripts\python tools\lint_platform.py fixtures\workspace_bad
```

```
DQ-01 config/gold_table.csv:4 Gold table fact_delivery has no active DQ check in dq_check.csv
LAY-01 config/load_table.csv:2 KNA1 (SYS_A) has a row filter: LAND1 = 'DE'
CFG-02 config/load_table.csv:5 VBAP (SYS_A) has 2 owner pipelines: pl_load_sales, pl_load_sales_intraday
NAM-01 fabric/pl_deliveries.DataPipeline/.platform:3 'pl_deliveries' must be lowercase snake case shaped pl_<verb>_<thing>
LAY-04 fabric/sm_sales.SemanticModel/definition/tables/fact_sales_order.tmdl:22 calculated column margin: build it in the Gold table instead
...
```

**The planted ID.** The stored bad export holds the marker `@@HARDCODED_ID@@` instead of a hard-coded GUID, because the repository's own push scan blocks every GUID that is not an all-zero placeholder: the same rule as DEP-01. The tests copy the export and plant a made-up GUID in the copy. Run on the stored copy, the linter reports every planted violation except DEP-01.

## The shared-code fix

- **Symptom.** Tables registered only for intraday loads got no column map rows, so their Silver views had no columns. Nothing failed.
- **Cause.** The procedure built its table list from the batch driver table only.
- **Fix.** The list is the union of both driver tables. The insert still adds only missing rows, so every table already mapped keeps its Silver names, and a second run adds nothing.
- **Proof.** A dry run inside a transaction that is rolled back; in this sample, the Python model of both versions in `test_std_column_map.py`.

## Tests

| Module | Covers |
|---|---|
| `test_std_linter_fixtures.py` | The bad export gives exactly the planted violations (rule ID, file, line); every automated rule is planted; the clean export gives none; the stored copy holds no real GUID; the command-line output and exit codes |
| `test_std_guid_rule.py` | All-zero placeholders are accepted (fully zero, logicalIds, upper case); real-looking GUIDs and a GUID with one non-zero early block are rejected; GUIDs are found with their line in any item file; config IDs are not item IDs |
| `test_std_linter_rules.py` | Each check alone on a small export: names, display names, calculated columns versus measures and quoted names, filters with spaces only, inactive rows, multi-line CSV fields, case-insensitive DQ matching, one owner per system and table |
| `test_std_column_map.py` | Before the fix the intraday-only table gets no columns; after it, it does; the fix only adds; existing names are kept; a table in both drivers is mapped once; a second run adds nothing; the T-SQL reads both drivers and never updates or deletes |
| `test_std_rules_catalogue.py` | Unique rule IDs; 8 areas; the areas table matches the rules; every rule has a reason and a check; the automated rules are exactly the linter's checks |

Run from the repository root (Python 3.8 venv with pytest):

```
.venv\Scripts\python -m pytest samples/platform-standards-linter/tests
```

## Not covered

- **The CI pipeline file.** The linter is a plain script with an exit code; wiring it into a build pipeline is left out.
- **Rules that need data.** Reserved members, grain, version overlaps and parity are checked by queries in a review or by registered DQ checks, not by the linter.
- **Writers outside the export.** The linter reads one workspace, so a second writer elsewhere (ORC-01) is found only by review.
- **Pipeline-level filters.** LAY-01 reads the load config; a `WHERE` written directly into a pipeline's copy query is not parsed.
- **Calculated tables** in models (an open decision in the rules file).
- **Running the T-SQL.** The procedures are not executed by the tests; their logic is played by `sql/column_map.py` and their text is checked.
- **Duplicate Silver names** when two source columns share the same dictionary text.
