# Platform standards: one rule book, checked by a tool and in review

From my work: rebuilt from the platform standards I wrote for a shared Fabric platform at a manufacturer: one written set of architecture rules, put into practice through shared-code fixes and reviews of new builds.

Client code and data are confidential, so every name, number and row here is invented.

**What it is for:** when several teams build on the same Fabric platform, everything stays consistent only if they follow the same rules. This project shows the rule book, a tool that checks the rules a machine can check on every change, and a review checklist for the rules that need a person.

## 1 At a glance

![One rule book, checked two ways](diagrams/00_at_a_glance.svg)

- **One rule book.** [standards/architecture_rules.md](standards/architecture_rules.md) holds 28 rules in 8 areas, for example: names follow one pattern, every Gold table has a data-quality check, no environment ID is written into an item, Bronze keeps every source row.
- **Checked two ways.** 6 rules are checked by a tool, [tools/lint_platform.py](tools/lint_platform.py), on every change. The other 22 need judgement, so a reviewer checks them with one checklist, [reviews/review_checklist.md](reviews/review_checklist.md).
- **Fixed before release.** Every finding names the rule, the file and the line, and is fixed before the change goes to test and production.
- **Lessons become rules.** When a review finds a problem in shared code, the fix only adds (nothing existing changes), and the rule book gets a new or sharper rule, so the same problem cannot come back.

## 2 Architecture

![Architecture](diagrams/07_architecture.svg)

- **The input is a workspace export:** `fabric/` holds the items in Fabric git format, `config/` a CSV export of the control tables (rows in a metadata database that tell the pipelines what to do) in `sqldb_meta`.
- **The linter is a plain script with an exit code**, so any build pipeline can run it. The build and release pipeline files are not part of this project.
- **The linter sees one workspace.** A second writer in another workspace is found by the reviewer, which is why ORC-01 is a review rule.

## 3 How a run works

![The full loop, step by step](diagrams/01_governance_loop.svg)

- **The full loop:** the rule book (1) feeds the tool (2) and the review (3); their findings (4) block or release the change; a problem in shared code gets an additive fix (5) and a sharper rule (6). The same loop as a Mermaid chart: [diagram.md](diagram.md).

![Linter run](diagrams/02_linter_run.svg)

- **Six checks in order**, one function per automated rule, run by `lint_workspace`. Every check adds its findings; none stops the run.
- **Output:** one line per finding, `rule ID file:line message`, sorted by file, line and rule ID, then `Findings: <count>`. Exit code 1 when there is any finding.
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

## 4 Data model and control tables

![Data model](diagrams/04_data_model.svg)

- **Rule catalogue:** one row per rule with ID, rule, why and check (the key, history and grain rules follow Kimball's framework); an areas table that the tests compare with the rules; two open decisions.
- **What the linter reads:** `.platform`, item and `.tmdl` files under `fabric/`; `load_table.csv`, `gold_table.csv` and `dq_check.csv` under `config/`. The control-table export is not scanned for GUIDs: environment IDs belong there.
- **Column-map tables** ([sql/00_meta_tables.sql](sql/00_meta_tables.sql)): two driver tables (batch and intraday), the source column catalogue and the column map, from which the Silver views are generated.

## 5 Key logic

![Rule checks](diagrams/08_rule_checks.svg)

- **Each automated rule is one function**: what it reads, what it flags and what it lets through are in the table, with the planted example from `fixtures/workspace_bad`.
- **DEP-01 placeholders:** a GUID is allowed only when its first four blocks are zero (`00000000-0000-0000-0000-…`); the last block can be a counter, as in a logicalId.

![Review example](diagrams/03_review_example.svg)

- **Symptom.** Tables registered only for intraday loads got no column map rows, so their Silver views had no columns. Nothing failed.
- **Cause.** The shared procedure ([before](sql/sp_build_column_map_before.sql)) built its table list from the batch driver table only.
- **Fix** ([after](sql/sp_build_column_map_fixed.sql)). The list is the union of both driver tables, behind a database guard. The insert still adds only missing rows, so every table already mapped keeps its Silver names, and a second run adds nothing.
- **Proof.** A dry run inside a transaction that is rolled back; in this project, the Python model of both versions ([sql/column_map.py](sql/column_map.py)) in `test_std_column_map.py`.

## 6 Folder map

![Folder map](diagrams/05_folder_map.svg)

- **Steps 1 and 6** live in `standards/`, **step 2** in `tools/` and `fixtures/`, **steps 3 and 4** in `reviews/`, **step 5** in `sql/`.
- **[reviews/example_review.md](reviews/example_review.md)** is a fictitious review written with the checklist: a calendar overwritten nightly by two pipelines, with evidence, impact and the fix asked per finding.
- **`fixtures/workspace_clean/`** is a tiny export with no findings (two notebooks, a pipeline, a semantic model, three control-table CSVs); **`fixtures/workspace_bad/`** is the same export with one or two planted violations of each automated rule.

## 7 How it is tested

![Tests](diagrams/06_tests.svg)

- **pytest, pure Python** (no Spark): five modules, each with its own fake data.
- **The stored exports are the main fixture:** the bad one gives exactly the planted violations, the clean one none.
- **The hard-coded ID is planted by the test.** The stored bad export holds a marker instead of a real-looking GUID, because this repository's own scan blocks any GUID that is not an all-zero placeholder (the same rule the linter checks). The test copies the export and plants a made-up GUID in the copy.
- **The T-SQL is not executed:** its logic is played by `sql/column_map.py`, and its text is checked (both drivers read, never an update or a delete).

Run from the repository root (Python 3.8 venv with pytest):

```
.venv\Scripts\python -m pytest projects/platform-standards-linter/tests
```

## Kimball's framework in this project

The design follows Kimball and Ross, *The Data Warehouse Toolkit*, 3rd edition (Wiley, 2013). The rules of the key, history and quality areas put the book's techniques into one written standard; each row names the technique, the rule that carries it and the passage it rests on. All the book references of the portfolio are in [KIMBALL_REFERENCES.md](../../KIMBALL_REFERENCES.md).

| Technique | Where in this project | The Data Warehouse Toolkit (3rd ed.) |
|---|---|---|
| Unknown and not-applicable rows | KEY-01: every dimension has the -1 "Unknown" and -2 "Not assigned" members | Ch. 2, p. 42: a default row for the unknown or not applicable condition; Ch. 2, p. 48 for attributes |
| Surrogate key pipeline (ETL subsystem 14) | KEY-02: a fact carries a surrogate key for every dimension, and a failed lookup becomes -1 or -2, never NULL | Ch. 19, p. 476: "...a match for every incoming natural key or a default value." |
| Declaring the grain | KEY-03: each Gold table states its grain in its header, with a registered uniqueness check on it | Ch. 2, p. 39: "Declaring the grain is the pivotal step in a dimensional design." |
| Slowly changing dimension type 2, surrogate and durable keys | HIS-01 and HIS-03: versions with `valid_from`, `valid_to` and `is_current`; the surrogate key names a version, the member key the member; a correction is a new version | Ch. 2, p. 54 (type 2), p. 46-47 (surrogate and durable keys) |
| Data quality screens (ETL subsystem 4) | DQ-01, checked by the linter: every active Gold table has at least one active DQ check | Ch. 19, p. 457 |
| Version migration (ETL subsystem 26) | DEP-01 and DEP-02: every item reaches test and production through git and the release pipeline, with the environment IDs bound at deployment | Ch. 19, p. 488: "...from development to test and on to production..." |
| Metadata repository (ETL subsystem 34) | The column map and the source column catalogue in `sql/00_meta_tables.sql`, from which the Silver views are generated | Ch. 19, p. 495 |

## 8 What it does not cover

- **The CI pipeline file.** The linter is a plain script with an exit code; wiring it into a build pipeline is left out.
- **Rules that need data or other workspaces.** Reserved members, grain, version overlaps and parity are checked by queries in a review or by registered DQ checks, not by the linter. A second writer elsewhere (ORC-01) is found only by review.
- **Pipeline-level filters and calculated tables.** LAY-01 reads the load control table; a `WHERE` written directly into a pipeline's copy query is not parsed. Calculated tables in models are an open decision in the rules file.
- **Running the T-SQL, and duplicate Silver names.** The procedures are not executed by the tests. Two source columns that share the same dictionary text would get the same Silver name; this is not handled.
