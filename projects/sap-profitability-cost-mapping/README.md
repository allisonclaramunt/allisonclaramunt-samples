# Profitability analysis across two SAP source systems: cost fields picked by SAP field code, proven by a before/after reconciliation

From my work: rebuilt from a profitability-analysis (SAP CO-PA) fix I delivered on a manufacturer's Microsoft Fabric platform, where I restored a cost line for one of two SAP source systems and proved, row by row, that nothing else moved.

A self-contained project showing a pattern I use in Microsoft Fabric data platforms. All names and data are fictitious.

## 1 At a glance

![Before and after: cost fields picked by name, then by SAP field code](diagrams/00_at_a_glance.svg)

- **The challenge.** A shared transformation built the material costs of one SAP source system by adding every Silver column whose *name* started with a given prefix. The Silver names come from control tables (rows in a metadata database that tell the pipelines what to do). When those control rows were regenerated with new long names, the prefix matched nothing, the sum over no columns was 0, and the run stayed green.
- **The fix.** `nb_transform_profitability` finds each KPI field by the **SAP field code** at the end of the Silver name (`not_set_VV216` → `VV216`). Which fields make each KPI, per SAP system and with which sign, is a control table of its own, `meta.kpi_field`. Three rules: an empty value counts as 0; a field with no column logs a warning and the others are still added; two columns for one field stop the run.
- **The proof.** `nb_reconcile_snapshots` compares the Gold fact before and after the run, column by column and row by row: only the fixed KPI of the fixed SAP system and the margins built on it may move, each margin by exactly the KPI's change, and the other SAP system must stay identical. Before it gives a verdict, it plants five known faults in copies of the "after" snapshot and must find every one.
- [diagram.md](diagram.md) has the run as a Mermaid chart; [diagrams/source/diagrams.py](diagrams/source/diagrams.py) draws the pictures.

## 2 Architecture

![Profitability data from two SAP source systems: layers, control tables and checks](diagrams/01_architecture.svg)

- **Bronze and Silver stay raw.** One Delta table per SAP CO-PA line-item table (CE1OC01 for SYS_A, CE1OC02 for SYS_B) with every source column. Silver only renames, from the control table `meta.column_map`, to `<long name>_<SAP field>`.
- **One shared transformation, two SAP systems.** `nb_transform_profitability` runs once per SAP system with the same code; only the control rows differ. It writes the rows of its system into `gold.fact_profitability` and keeps every Silver column next to the KPIs and margins.
- **Control tables in `sqldb_meta`:** `meta.load_table` (which SAP systems and tables), `meta.column_map` (the Silver name of every SAP column) and `meta.kpi_field` (the SAP fields of each KPI). Adding a field to a KPI is a new control row, not new code.
- **Checks next to the data.** `nb_reconcile_snapshots` keeps a snapshot before and after each run and compares them; `sql/04_gold_checks.sql` runs the same checks on the SQL endpoint when the fact is too large to compare in Python.

## 3 How a run works

![One run of pl_refresh_profitability](diagrams/02_run.svg)

- **Steps 1 to 3:** read the SAP systems of the load group and every `meta.kpi_field` row, then save a snapshot of the Gold fact *before* anything changes.
- **Step 4:** the shared transformation runs for both SAP systems at the same time. Each run replaces only its own rows (`replaceWhere source_system = ...`) and returns its warnings, so a missing field is visible in the run output.
- **Steps 5 and 6:** snapshot *after*, self-test, then the comparison. When the self-test or any check fails, the notebook raises and `fail_reconcile` ends the run red with the reason.

![How one KPI field is found](diagrams/03_field_lookup.svg)

- **Field by field.** The table in the picture is the regeneration that broke the name-based version: VV210 to VV220 kept their SAP codes and lost the `material_costs_` prefix. The new lookup finds all eleven under both names; VV221 (trade goods) and VV270 (material overhead) sit in the same table but are not material costs, so they are never added.

## 4 Data model and control tables

![Data model: the control tables, the coverage view and the Gold fact](diagrams/04_data_model.svg)

- **`meta.column_map`** has a check constraint: every Silver name ends with `_` plus its SAP field. That one naming rule is all the transformation relies on.
- **`meta.kpi_field`** has one row per SAP field of a KPI in one SAP system, with sign -1 for costs (stored positive in CO-PA value fields) and +1 for sales and credits. SYS_B material costs are the eleven fields VV210 to VV220.
- **`meta.v_kpi_field_coverage`** applies the three rules one step earlier, on the control rows themselves: every KPI field should have exactly one Silver column. A 0 or a 2+ shows up here before a run.
- **`gold.fact_profitability`** holds one row per CO-PA line item and currency type for both SAP systems: the key, the fiscal year, every Silver column, five KPIs and three margins. A column of the other SAP system is empty on a row.
- **`data/reconcile_rule.json`** tells the reconciliation which SAP system and which KPI the change is about, which columns follow it, which fiscal year is still open (reported, not compared) and the tolerances.

## 5 Key logic

![The reconciliation: prove the check, then prove the change](diagrams/07_reconcile.svg)

- **Find by code, never by name.** `find_column_by_sap_field(columns, "VV216")` returns the one column ending with `_VV216`, `None` when there is none, and raises when there are two. `kpi_column` adds `sign x coalesce(column, 0)` over the KPI's fields and records a warning for every field it could not find.
- **Margins are plain sums,** because costs are negative: material margin = ex-factory sales + material costs; net contribution = material margin + production costs; gross margin = net contribution + fixed production costs.
- **The reconciliation, in order:** schema (same names, types, order); keys (no row lost or added in a closed year); totals per SAP system, fiscal year and currency type (frozen columns unchanged, and the fixed KPI must have moved); row by row (the other SAP system identical in every column, margins moving by exactly the KPI's change); formulas on every row after the run (KPI equals its SAP fields, never empty; margins add up; raw material never above material).
- **The check checks itself.** `self_test` runs every check on the real "after" snapshot (0 FAIL expected) and on five planted faults: not deployed, other SAP system changed, one cost field left out, a row lost, a column dropped. Each must give at least one FAIL, or the run ends red: a check that misses a planted fault proves nothing.

![One SYS_B row: from SAP value fields to the margins](diagrams/08_margins.svg)

- **One row, by hand.** The picture reads its figures from `data/snapshots/after`; the same row in `data/snapshots/before` has material costs 0.00 and a material margin equal to sales, which is what the old version produced after the regeneration.

## 6 Folder map

![Folder map: every folder and file, and when it is used](diagrams/05_folder_map.svg)

- **[fabric/](fabric/)** holds [pl_refresh_profitability](fabric/pl_refresh_profitability.DataPipeline/pipeline-content.json), [nb_transform_profitability](fabric/nb_transform_profitability.Notebook/notebook-content.py) and [nb_reconcile_snapshots](fabric/nb_reconcile_snapshots.Notebook/notebook-content.py).
- **[sql/](sql/)** holds the control tables with their seed rows ([01](sql/01_meta_load_table.sql), [02](sql/02_meta_column_map.sql), [03](sql/03_meta_kpi_field.sql), with the coverage view) and the endpoint checks ([04](sql/04_gold_checks.sql)).
- **[data/](data/)** holds fake CO-PA line items of SYS_A (14 rows) and SYS_B (16 rows, with an empty material line, a credit note and an open-year row), the column map before and after the regeneration, the KPI control rows, the reconciliation rule and the two snapshots.
- **[legacy/](legacy/)** keeps the name-based version, only so the tests can reproduce the fault. **[checks/](checks/)** runs the reconciliation from the command line (`compare_snapshots.py`) and rebuilds the snapshots on local Spark (`make_snapshots.py`).

## 7 How it is tested

![Tests: each module, what it proves and the data it uses](diagrams/06_tests.svg)

- **Run from the repository root** (Python 3.8 venv with pyspark and pytest):

  ```
  .venv\Scripts\python -m pytest projects/sap-profitability-cost-mapping/tests
  .venv\Scripts\python projects/sap-profitability-cost-mapping/checks/compare_snapshots.py projects/sap-profitability-cost-mapping/data/snapshots/before projects/sap-profitability-cost-mapping/data/snapshots/after
  ```

- **Old vs new on local Spark.** The notebook is loaded with its `# fabric-only` cell skipped. Under the old names both versions give the same figures; after the regeneration the old one gives 0 on every SYS_B row with no warning, and the new one gives the same figures as before. SYS_A is identical in both versions.
- **The rules.** Empty values, a missing field (warning, others still added), two columns for one field (error), a renamed long name, fields outside the KPI, margins and a credit note, each on a one-row frame.
- **The reconciliation.** 0 FAIL on the real snapshots; each planted fault found by its own check; a check that finds nothing fails the self-test; the command line returns 0, and 1 when "before" and "after" are swapped.
- **The control rows.** Every Silver name ends with its SAP field; every KPI field has exactly one column; the regeneration changed long names only; the T-SQL seed rows equal the CSV files.

## Kimball's framework in this project

The design follows Kimball and Ross, *The Data Warehouse Toolkit*, 3rd edition (Wiley, 2013). Each row names the technique, where this project applies it and the passage it rests on. All the book references of the portfolio are in [KIMBALL_REFERENCES.md](../../KIMBALL_REFERENCES.md).

| Technique | Where in this project | The Data Warehouse Toolkit (3rd ed.) |
|---|---|---|
| Profit and loss facts | `gold.fact_profitability`: one row per CO-PA line item and currency type, from ex-factory sales down through material margin and net contribution to gross margin. The KPIs and margins are stored as columns, so no report has to work them out | Ch. 6, p. 189: "...arrange these revenues and costs in sequence from the top line..."; margins stored as physical columns: Ch. 15, p. 371 |
| Conformed facts | `meta.kpi_field` gives each KPI its own SAP fields per SAP system (SYS_A material costs from five fields, SYS_B from eleven), so one column means the same on a SYS_A row and a SYS_B row | Ch. 2, p. 43: "...the conformed facts should be identically named..."; the rule in full: Ch. 2, p. 42-43 |
| Data quality screens (ETL subsystem 4) | `nb_reconcile_snapshots`: structure screens (schema, keys) and business rule screens (each KPI equals its SAP fields, margins add up, raw material never above material, only the fixed KPI moved). A failure ends the run red: the book's first response to a failed screen, halting the process (p. 458) | Ch. 19, p. 458: "Business rule screens implement more complex tests..." |
| Recovery and restart (ETL subsystem 24) | Each run replaces only the rows of its SAP system (`replaceWhere source_system = ...`), so a rerun backs out what it wrote and loads it again | Ch. 19, p. 487: "...backing out the whole job and restarting it." |
| Parallelizing (ETL subsystem 31) | The shared transformation runs for both SAP systems at the same time | Ch. 19, p. 492 |
| Metadata repository (ETL subsystem 34) | `meta.column_map` holds the technical metadata (the SAP field behind every Silver name), `meta.kpi_field` the business metadata (the fields and sign of each KPI) | Ch. 19, p. 495: "...the process metadata, technical metadata, and business metadata." |

## 8 What it does not cover

- **The SAP extraction** into Bronze and the generation of the rename-only Silver tables from `meta.column_map`.
- **The semantic model and the report** on top of the fact, and their refresh.
- **The promotion of the fix** from the development branch to the test environment.
- **Volume.** The reconciliation compares full rows in Python, which suits a small fact. At real volume the totals, schema and row formulas run as SQL on the endpoint ([sql/04](sql/04_gold_checks.sql)) and only their small results are compared; amounts stored as floating point there need a tolerance of a few cents on large amounts.
- **Running the T-SQL and the pipeline.** They are not executed by the tests; they show the shape.
