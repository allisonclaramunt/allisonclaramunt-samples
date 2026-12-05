# Faster Power BI report pages on a Fabric semantic model, with the figures proven unchanged

From my work: rebuilt from the report-speed work I delivered on a manufacturer's SAP-based operations dashboard in Microsoft Fabric, where I made slow report pages many times faster without changing a figure.

A self-contained project showing a pattern I use in Microsoft Fabric data platforms. All names and data are fictitious.

## 1 At a glance

![At a glance: measure the real query, rewrite, prove, then claim](diagrams/00_at_a_glance.svg)

- **Measure what users wait for.** Every timing comes from the query the visual really sends, taken from a Power BI Desktop Performance Analyzer export. `perf_check` reads the export, lists the duration of each visual and saves its real DAX query.
- **Rewrite beside the original.** Each slow measure stays in the model as `<name> (before)` next to its fast twin, so both run on the same data at the same moment. Three patterns are covered: a unit list filtered by the whole fact table, a filter measure that answers 1 on empty combinations, and an expensive check that runs before a cheap one.
- **A band table in Gold.** Value bands for two change slicers are rows in `gold.dim_change_band`, built and checked by `nb_build_change_bands` (no gap, no overlap, every value in exactly one band), instead of limits written inside DAX.
- **No figure, no claim.** `perf_check` reports "at least N x faster" only when the rows before and after are equal. Otherwise it lists the differences and claims nothing.
- [diagram.md](diagram.md) has the tuning round as a Mermaid diagram; [diagrams/source/diagrams.py](diagrams/source/diagrams.py) draws the pictures.

## 2 Architecture

![Where each part sits: Gold, the band notebook, the model, the page and the measuring tool](diagrams/01_architecture.svg)

- **Gold** (`lh_gold`) holds a daily inventory snapshot per material and plant, sales order lines and four dimensions. `nb_build_change_bands` writes the band table next to them.
- **The model** `sm_inventory` imports Gold through the lakehouse SQL endpoint. It carries the facts, the dimensions, two band tables without relationships, and seven slow measures beside their fast twins. The same measure patterns apply to a Direct Lake model.
- **The page** has a matrix (material group > material > plant) with two band slicers and visual filters "is 1" on the two band measures.
- **The measuring tool** `perf_check` runs locally on Performance Analyzer exports and result rows saved as CSV.

## 3 How a tuning round works

![One tuning round, step by step](diagrams/02_method.svg)

- **Steps 1 to 3: find the cost.** Record the page in the Performance Analyzer, export it, take the `QueryText` of the slow visual (`--save-queries` writes it as a `.dax` file), then run that query one column at a time at the visual's lowest level.
- **Steps 4 and 5: build and run both.** Write the fast twin beside the slow measure, then run the real query on both versions and save the rows as CSV.
- **Step 6: the figure guard.** Same keys, same figures within a rounding tolerance, and a blank only equal to a blank. Any difference sends the round back to step 4, and no speed-up is reported.
- **Steps 7 and 8: time and release.** Several runs each, without cache, before and after in the same session, reported as ranges. Runs more than 60 minutes apart get a warning, because load on a shared capacity moves timings. After the release, the live page is measured again.

![Why I time the real query](diagrams/08_real_query.svg)

- **The real query does more than a summary query.** For a matrix with visual filters, Power BI first evaluates the filter measures for every material group x material x plant (`__ValueFilterDM0`), and only then the visible columns. That leaf-level step is where slow measures show up, so it is the step to time.

## 4 Data model

![sm_inventory: two facts, four dimensions and two band tables](diagrams/03_data_model.svg)

- **`fact_inventory_position`**: one row per snapshot day, material and plant; stock quantity, stock value in EUR, moving price in the plant's currency (0 on positions without stock) and `has_stock`, built in Gold so the measures need no calculated column.
- **`fact_sales_order_line`**: one row per sales order line (VBAP) with its sales unit; the unit measures show a unit only when a cell holds one unit.
- **Dimensions**: `dim_date`, `dim_material` (MATNR, material group), `dim_plant` (WERKS, currency), `dim_unit_of_measure` (MEINS). All relationships are many-to-one, single direction.
- **`value_change_band` and `price_change_band`**: two import tables over `gold.dim_change_band`, one per band group, with no relationship. Power BI cannot join a measure to a range, so one membership measure per group tests the picked bands.

## 5 Key logic

![The band table on a number line](diagrams/04_band_table.svg)

- **Bands as rows (Kimball's dynamic value banding).** Each band has a group, a slicer order, a label, a lower limit (included), an upper limit (excluded) and a kind: `range`, `zero` or `blank`. In DAX a blank equals 0, so 0 and "no value on one of the days" get bands of their own, and the measures test blank first, then 0, then the ranges.
- **Checked before writing.** `build_band_table` refuses a gap, an overlap, a closed outer end, a missing zero band or limits on a zero or blank band. `sql/01_gold_change_band_checks.sql` proves the written table the same way on the SQL endpoint. A new limit is a changed row and a model refresh, not a measure edit.
- **A price of 0 is no price.** Positions without stock carry a price of 0, so a change from or to 0 lands in "No price on one of the days" and never looks like a price change.

![Three slow patterns and their fast rewrite](diagrams/05_measure_patterns.svg)

- **Group the fact, do not filter by it.** `Order Unit (before)` builds the unit list with `CALCULATETABLE ( VALUES ( unit_code ), fact_sales_order_line )`, which filters the dimension by the whole fact table in every cell. `Order Unit` uses `SUMMARIZE ( fact_sales_order_line, dim_unit_of_measure[unit_code] )`: one grouped scan of the cell's own rows. This is what makes "Expand all" down to order lines usable.
- **Nothing on empty combinations.** A filter measure that returns 1 where no inventory row exists makes the visual evaluate the full cross-join of three dimensions. The fast band measures return nothing there, answer 1 at once when no band is picked, and work out the change only when a band is picked and the row ever had stock.
- **Cheap test first, day once.** The fast price measures read the price on the first or last snapshot day (found once, without material and plant filters, so it is the same small query for every row) and run the expensive "one material in one plant" check only where a price above 0 exists.
- **Same meaning, proven on data.** One edge case differs: a material missing on the last snapshot day shows no price, where the old measure showed its last earlier price. The figure guard on real rows shows whether that case exists before anything is claimed.

## 6 Folder map

![Folder map: every folder and file, and when it is used](diagrams/06_folder_map.svg)

- **[fabric/](fabric/)** holds [nb_build_change_bands](fabric/nb_build_change_bands.Notebook/notebook-content.py) and the model in TMDL ([sm_inventory](fabric/sm_inventory.SemanticModel/definition)): the slow and fast measures are in [fact_inventory_position.tmdl](fabric/sm_inventory.SemanticModel/definition/tables/fact_inventory_position.tmdl) and [fact_sales_order_line.tmdl](fabric/sm_inventory.SemanticModel/definition/tables/fact_sales_order_line.tmdl).
- **[perf_check/](perf_check/)** is the local tool: [performance_export.py](perf_check/performance_export.py) reads exports, [figure_guard.py](perf_check/figure_guard.py) compares result rows, [compare_runs.py](perf_check/compare_runs.py) is the command line.
- **[sql/](sql/)** holds the read-only checks of the band table; **[data/](data/)** the fake exports (and [the script that writes them](data/performance_analyzer/make_fake_exports.py)), the result rows and `stock_changes.csv`.
- **Try the tool** from this folder:

  ```
  python -m perf_check.compare_runs --before data/performance_analyzer/before_run1.json data/performance_analyzer/before_run2.json --after data/performance_analyzer/after_run1.json data/performance_analyzer/after_run2.json --before-rows data/results/matrix_before.csv --after-rows data/results/matrix_after.csv --key material,plant
  ```

  With `--after-rows data/results/matrix_after_wrong.csv` it lists the two changed figures and reports no speed-up (exit code 2).

## 7 How it is tested

![Tests: each module, what it proves and the fake data it uses](diagrams/07_tests.svg)

- **Run from the repository root:**

  ```
  .venv\Scripts\python -m pytest projects/report-performance-tuning/tests
  ```

- **Plain Python, no Spark.** The band notebook is loaded with its `# fabric-only` cell skipped; the suite runs in about a second.
- **Four modules:** the band table (a wide sweep of values, every limit and its neighbours, refused definitions), the export reader and timing comparison over fake exports with the real structure, the figure guard and the command line, and static checks of the TMDL (every slow measure has a fast twin that uses the fast pattern).

## Kimball's framework in this project

The design follows Kimball and Ross, *The Data Warehouse Toolkit*, 3rd edition (Wiley, 2013). Each row names the technique, where this project applies it and the passage it rests on. All the book references of the portfolio are in [KIMBALL_REFERENCES.md](../../KIMBALL_REFERENCES.md).

| Technique | Where in this project | The Data Warehouse Toolkit (3rd ed.) |
|---|---|---|
| Dynamic value banding | `gold.dim_change_band`: one table for both band groups, each band with its group, slicer order, label and limits. Power BI cannot join a measure to a range, so a membership measure per group does the work of the book's less-than and greater-than join | Ch. 10, p. 292: "The band definition table can contain as many sets of different reporting bands as desired."; the technique in short: Ch. 2, p. 64 |
| Periodic snapshot fact table | `fact_inventory_position`: one row per snapshot day, material and plant | Ch. 2, p. 43: "...over a standard period, such as a day, a week, or a month."; the inventory snapshot: Ch. 4, p. 113 |
| Semi-additive and non-additive facts | `Stock Value EUR` adds stock across materials and plants but only on the last snapshot day of the selection, never across days; the moving price is never added, only read for one material in one plant | Ch. 2, p. 42: "...additive across all dimensions except time."; inventory balances: Ch. 4, p. 114 |
| Transaction fact table | `fact_sales_order_line`: one row per sales order line (VBAP) | Ch. 3, p. 79: "...one row per transaction or one row per transaction line."; Ch. 2, p. 43 |
| Testing query response times | Every timing is the query the visual really sends, measured before and after with the figures proven equal, and measured again on the live page after the release | Ch. 17, p. 423: "The developers also will be the first to realistically test query response times." |

## 8 What it does not cover

- **Running DAX.** The tests do not run the measures; they check the TMDL text, and the figure guard compares rows that a real run produces (by the visual's real query or "Export data").
- **Clearing the cache.** Cold-cache timings come from the analyst's setup (for example restarting Desktop or clearing the cache in a DAX tool before each run); the tool only reads what was recorded.
- **The report itself** and the Gold notebooks behind the facts and dimensions.
- **Storage engine traces.** Server timings per storage engine query are a further step; the Performance Analyzer export is the starting point here.
