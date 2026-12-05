# Front-end test of a Power BI report against its model

From my work: rebuilt from the full front-end test I ran on the business reports of a manufacturer's Fabric data platform before a release.

A report in PBIR format and its TMDL model are checked file by file, before anyone opens them: every field exists, every matrix is bound and its saved levels are keyed right, every button and bookmark lands somewhere. Then the tool writes the click-through plan a person still works through: every tab, button, matrix level, slicer alone, slicer pair and all slicers together.

A self-contained project showing a pattern I use in Microsoft Fabric data platforms. All names and data are fictitious.

## 1 At a glance

![At a glance: test the report against its model before anyone clicks](diagrams/00_at_a_glance.svg)

- **Static checks on the files in git.** `checks/front_end_test.py` reads the report folder (`rep_plant_output.Report`) and the model folder it is bound to (`sm_plant_output.SemanticModel`), and runs six checks: field, matrix, level_key, button, bookmark and tab. A finding names the check, the page, the visual and what is wrong; any finding gives exit code 1.
- **A test plan for what files cannot prove.** The same run lists every case a person clicks in the report editor, live on the model: 47 cases for the example report, written to a CSV with an empty `result` column, so the click-through becomes evidence.
- **No Fabric call, no capacity.** The tool reads the files a git-synced workspace stores, with the Python standard library only. It runs on a laptop or as a build step.
- [diagram.md](diagram.md) has one run as a Mermaid diagram; [diagrams/source/diagrams.py](diagrams/source/diagrams.py) draws the pictures.

## 2 Architecture

![Architecture: what lives in git, what the tool reads, what a person still does](diagrams/01_architecture.svg)

- **Git holds both items in Fabric git format.** The report is a PBIR folder: `definition.pbir` binds it to the model by relative path, `pages.json` lists the tabs, each visual is one `visual.json`, and each bookmark is one `.bookmark.json`. The model is TMDL: one file per table with its columns, measures and hierarchies.
- **Two readers and one test.** `pbir_report.py` reads pages, visuals, bookmarks and every field a visual uses; `tmdl_model.py` reads tables, columns, measures and the column behind each hierarchy level; `front_end_test.py` runs the checks, builds the plan and owns the command line.
- **The report editor stays outside.** The person who clicks through the plan uses the report live on the model, with real data. That part is not automated here.

## 3 How a run works

![One run of front_end_test.py, step by step](diagrams/02_run.svg)

- **Steps 1 to 3: read.** `definition.pbir` gives the model folder (`--model` overrides it); no model folder with tables stops the run with exit code 2. Then the model, then the report: pages in tab order, visuals in their tab order.
- **Steps 4 and 5: the six checks,** then the findings, grouped by check, one line each, for example `LEVEL_KEY  plan_vs_actual / matrix_plan_by_calendar: saved level 3 (dim_date[Calendar.Week]) has no identity key: opening a row fails`.
- **Steps 6 and 7: the plan,** built even when there are findings, and written to CSV with `--plan`. Exit code 0 when clean, 1 when anything was found.

```
python checks/front_end_test.py fabric/rep_plant_output.Report --plan test_plan.csv
```

![The six static checks: what each reads, its rule and the defect planted for it](diagrams/03_checks.svg)

- **Each check has its planted defect.** The copy under `tests/fixtures/` is the clean report with 9 defects of the kind a report collects when the model or the pages change under it: a renamed measure, a filter on a dropped column, a matrix left without values, two badly keyed saved levels, a button to a removed page, a button to a deleted bookmark, a bookmark to a renamed page, and an empty tab.

## 4 Data model

![Data model: the example report, where its buttons go, and the model it reads](diagrams/04_data_model.svg)

- **The report, `rep_plant_output`:** 4 tabs and 24 visuals. `home` holds the page buttons and one bookmark button; `output_overview` (3 slicers, a card, a chart, a matrix), `scrap_analysis` (2 slicers, a matrix, a table with a visual-level filter) and `plan_vs_actual` (4 slicers, a matrix on the Calendar hierarchy, a bookmark button). Two bookmarks: `bm_scrap_pl01` and `bm_plan_current_year`.
- **The model, `sm_plant_output`:** a Direct Lake model on the Gold lakehouse with `fact_production` (day x plant x work centre x material x order, from SAP confirmations AFRU and planned operations AFVV) and four dimensions. Six measures: Confirmed, Scrap and Planned Quantity, Scrap %, Yield % and Plan Attainment %. `dim_date` has the hierarchy Calendar: Year (`year`), Month (`month_name`), Week (`iso_week`).
- **What the tool keeps of them:** per table the set of columns, of measures and of hierarchies with the column of each level; per report the tabs, the pages with their visuals, the bookmarks with the page each opens, and the bookmark list.

## 5 Key logic

![Saved matrix levels: matched by position, keyed to their own row field](diagrams/07_level_keys.svg)

- **Saved matrix levels are matched by position.** A matrix saves the rows a user opened (`expansionStates`), one level per row field, each with an identity key. The editor matches level 1 to row 1, level 2 to row 2. A level without a key, or keyed to another column, shows "Error fetching data" when a row is opened with +, while "expand all" still works, so a quick look misses it. A new row field put on top shifts every saved level by one: the check compares each level's key with the row field at its own position, and with the level's column for a hierarchy level. An old name left in a level's `queryRefs` is not an error.
- **Fields are found anywhere in a visual.** The reader walks the whole `visual.json` and keeps every column, measure and hierarchy level that names a model table: projections, the sort, the `field` of a visual-level filter, saved levels. A reference through a query alias inside a filter's condition names no table and is left out; the filter's own `field` covers it.
- **Buttons, bookmarks and tabs.** A page button must open a page folder of the report; a bookmark button must apply a bookmark file; a bookmark must open an existing page, and `bookmarks.json` must list exactly the bookmark files. Every tab needs a folder and every folder a tab; a visible tab with no visual is an empty page a user would land on. A hidden page may be empty.

![The test plan: what a person clicks, and how each kind is counted](diagrams/08_test_plan.svg)

- **The plan counts what is worth clicking.** Every visible tab; every button; one row opened with + on every matrix level below the top; every slicer with one value and with several values; every pair of slicers on the same page, n(n-1)/2; and all slicers of a page together when it has at least 3 (with 2, all together is the pair). The example report gives 4 + 8 + 5 + 9 + 9 + 10 + 2 = 47 cases.

## 6 Folder map

![Folder map: every folder and file, and when it is used](diagrams/05_folder_map.svg)

- **[fabric/](fabric/)** holds the clean report [rep_plant_output](fabric/rep_plant_output.Report/definition) in PBIR and the model [sm_plant_output](fabric/sm_plant_output.SemanticModel/definition/tables) in TMDL.
- **[checks/](checks/)** holds [front_end_test.py](checks/front_end_test.py) (checks, plan, command line), [pbir_report.py](checks/pbir_report.py) and [tmdl_model.py](checks/tmdl_model.py), standard library only.
- **[tests/](tests/)** holds five pytest modules and [fixtures/rep_plant_output_defects.Report](tests/fixtures/rep_plant_output_defects.Report/definition), the report with its 9 planted defects. Folders under `fixtures` are skipped by the repository's Fabric item validator, because this copy is broken on purpose.

## 7 How it is tested

![Tests: each module, what it proves and the fake data it uses](diagrams/06_tests.svg)

- **Run from the repository root** (Python 3.8 venv; only pytest is needed):

  ```
  .venv\Scripts\python -m pytest projects/pbir-front-end-test/tests
  ```

- **Pure Python, five modules:** the model reader, the report reader, the checks, the test plan and the command line. No Spark, no Fabric, no report editor.
- **A check that passes for the wrong reason is caught.** The clean report must give no finding at all, and the defects copy must give exactly its 9 (check, page, visual), nothing more. Further tests plant one problem each in a writable copy: a row added on top of a matrix, more saved levels than rows, a bookmark list that differs from the files, a tab without a folder, a hidden empty page that must pass.

## Kimball's framework in this project

The test follows Kimball and Ross, *The Data Warehouse Toolkit*, 3rd edition (Wiley, 2013). Each row names the technique, where this project applies it and the passage it rests on. All the book references of the portfolio are in [KIMBALL_REFERENCES.md](../../KIMBALL_REFERENCES.md).

| Technique | Where in this project | The Data Warehouse Toolkit (3rd ed.) |
|---|---|---|
| BI application development | The checks read the report against the model it is bound to today, so a renamed measure, a dropped column or a saved matrix level left behind by a new row field is found in the files | Ch. 17, p. 423: "...revisited to account for the inevitable changes to the model..." |
| Version migration (ETL subsystem 26) | The static checks are a script with an exit code, so they can run as a build step before a report is released | Ch. 19, p. 488: "...deploying new corporate reports... should be equally rigorously tested and scripted..." |
| Testing before deployment | The test plan lists every case a person clicks before a release (tabs, buttons, matrix levels, slicers); its `result` column turns the usability test into evidence. Data quality and performance stay outside this tool | Ch. 17, p. 424: "...end-to-end system testing, including data quality assurance, operations processing, performance, and usability testing." |

## 8 What it does not cover

- **Data and rendering.** The tool does not run DAX or render a page: whether a visual shows the right figures, whether a row opened live returns data, and the visual review (legend, axis, sorting, widths) stay with the person working through the plan.
- **All of PBIR.** Only the parts the checks need are read. Not covered: report-level and page-level filters, drillthrough and tooltip pages, slicers synced across pages, field parameters, conditional formatting that names fields through an alias, custom visuals, themes.
- **Running the plan.** The plan is a checklist; no tool clicks it. Its `result` column is filled by hand.
- **The model itself.** The TMDL is read for names only: relationships, measure logic and the Gold tables behind the model are not tested here.
