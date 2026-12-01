# Sample: platform standards, a linter, a shared-code fix and reviews

One written set of rules for a shared Microsoft Fabric platform, checked by a linter and by a review, with a loop back when shared code is wrong.

A self-contained sample of a pattern I use in Microsoft Fabric data platforms. All names and data are fictitious.

A Fabric platform shared by several data products gets one written set of rules. The rules that a machine can check run in a linter on every change; the rest are checked in a review with a fixed checklist. When a review finds a defect in shared code, the fix is additive and the rule gets sharper.

The same loop as a Mermaid chart: [diagram.md](diagram.md).

## 1 At a glance

![Governance loop](diagrams/01_governance_loop.svg)

- **One source of truth.** [standards/architecture_rules.md](standards/architecture_rules.md) holds 28 rules in 8 areas; each rule says whether the linter (6 `automated`) or a reviewer (22 `review`) checks it.
- **Two ways to check.** [tools/lint_platform.py](tools/lint_platform.py) on every change; a person with [reviews/review_checklist.md](reviews/review_checklist.md) for the rest.
- **Fixes feed the rules.** A defect in shared code becomes an additive fix and a new or sharper rule (CFG-04, ORC-01).

## 2 Architecture

![Architecture](diagrams/07_architecture.svg)

- **The input is a workspace export:** `fabric/` holds the items in Fabric git format, `config/` a CSV export of the metadata database `sqldb_meta`.
- **The linter is a plain script with an exit code**, so any build pipeline can run it. The build and release pipeline files are not part of this sample.
- **The linter sees one workspace.** A second writer in another workspace is found by the reviewer, which is why ORC-01 is a review rule.

## 3 How a run works

![Linter run](diagrams/02_linter_run.svg)

- **Six checks in order**, one function per automated rule, run by `lint_workspace`. Every check adds its findings; none stops the run.
- **Output:** one line per finding, `rule ID file:line message`, sorted by file, line and rule ID, then `Findings: <count>`. Exit code 1 when there is any finding.
- **The planted ID.** The stored bad export holds the marker `@@HARDCODED_ID@@` instead of a hard-coded GUID, because the repository's own push scan blocks every GUID that is not an all-zero placeholder: the same rule as DEP-01. The tests copy the export and plant a made-up GUID in the copy. Run on the stored copy, the linter reports every planted violation except DEP-01.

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

## 4 Data model and configuration

![Data model](diagrams/04_data_model.svg)

- **Rule catalogue:** one row per rule with ID, rule, why and check; an areas table that the tests compare with the rules; two open decisions.
- **What the linter reads:** `.platform`, item and `.tmdl` files under `fabric/`; `load_table.csv`, `gold_table.csv` and `dq_check.csv` under `config/`. The config export is not scanned for GUIDs: environment IDs belong there.
- **Column-map tables** ([sql/00_meta_tables.sql](sql/00_meta_tables.sql)): two driver tables (batch and intraday), the source column catalogue and the column map, from which the Silver views are generated.

## 5 Key logic

![Rule checks](diagrams/08_rule_checks.svg)

- **Each automated rule is one function**: what it reads, what it flags and what it lets through are in the table, with the planted example from `fixtures/workspace_bad`.
- **DEP-01 placeholders:** a GUID is allowed only when its first four blocks are zero (`00000000-0000-0000-0000-…`); the last block can be a counter, as in a logicalId.

![Review example](diagrams/03_review_example.svg)

- **Symptom.** Tables registered only for intraday loads got no column map rows, so their Silver views had no columns. Nothing failed.
- **Cause.** The shared procedure ([before](sql/sp_build_column_map_before.sql)) built its table list from the batch driver table only.
- **Fix** ([after](sql/sp_build_column_map_fixed.sql)). The list is the union of both driver tables, behind a database guard. The insert still adds only missing rows, so every table already mapped keeps its Silver names, and a second run adds nothing.
- **Proof.** A dry run inside a transaction that is rolled back; in this sample, the Python model of both versions ([sql/column_map.py](sql/column_map.py)) in `test_std_column_map.py`.

## 6 Folder map

![Folder map](diagrams/05_folder_map.svg)

- **Steps 1 and 6** live in `standards/`, **step 2** in `tools/` and `fixtures/`, **steps 3 and 4** in `reviews/`, **step 5** in `sql/`.
- **[reviews/example_review.md](reviews/example_review.md)** is a fictitious review written with the checklist: a calendar overwritten nightly by two pipelines, with evidence, impact and the fix asked per finding.
- **`fixtures/workspace_clean/`** is a tiny export with no findings (two notebooks, a pipeline, a semantic model, three config CSVs); **`fixtures/workspace_bad/`** is the same export with one or two planted violations of each automated rule.

## 7 How it is tested

![Tests](diagrams/06_tests.svg)

- **pytest, pure Python** (no Spark): five modules, each with its own fake data.
- **The stored exports are the main fixture:** the bad one gives exactly the planted violations, the clean one none.
- **The T-SQL is not executed:** its logic is played by `sql/column_map.py`, and its text is checked (both drivers read, never an update or a delete).

Run from the repository root (Python 3.8 venv with pytest):

```
.venv\Scripts\python -m pytest samples/platform-standards-linter/tests
```

## 8 What it does not cover

- **The CI pipeline file.** The linter is a plain script with an exit code; wiring it into a build pipeline is left out.
- **Rules that need data or other workspaces.** Reserved members, grain, version overlaps and parity are checked by queries in a review or by registered DQ checks, not by the linter. A second writer elsewhere (ORC-01) is found only by review.
- **Pipeline-level filters and calculated tables.** LAY-01 reads the load config; a `WHERE` written directly into a pipeline's copy query is not parsed. Calculated tables in models are an open decision in the rules file.
- **Running the T-SQL, and duplicate Silver names.** The procedures are not executed by the tests. Two source columns that share the same dictionary text would get the same Silver name; this is not handled.
