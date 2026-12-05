# Microsoft Fabric engineering portfolio

Each folder rebuilds one pattern from data platforms I designed and delivered for clients: conformed dimensions over two SAP source systems, metadata-driven orchestration and ingestion, near-real-time SAP change data capture, profitability analysis, data quality, report performance and testing, CI/CD with hotfix promotion, platform standards and a Synapse-to-Fabric migration. Client code and data are confidential, so I rewrote each pattern from scratch: the data is invented; the projects are real. Every folder holds Fabric items in git format, the control tables that drive them (rows in a metadata database that tell the pipelines what to load, from where and how; a new table or file is a new row, not new code), small SAP-shaped data, diagrams and tests that run the logic on a laptop.

## Start here

1. **The overview below** shows where each project sits on a Microsoft Fabric platform.
2. **Pick a project** from the table and open its README: every section starts with a diagram (at a glance, architecture, how a run works, data model, key logic, folder map, tests), so you can follow it without reading the code.
3. **Run the tests** if you want to see it work: no Fabric workspace needed.

![What every project folder holds](diagrams/01_project_anatomy.svg)

## How the projects fit together

![Where each project sits on a Microsoft Fabric data platform](diagrams/00_overview.svg)

Every project's own README opens with its diagrams: at a glance, architecture, the run step by step, the data model, the key logic, the folder map and the tests.

## Projects

| Project | What it is for | How it works | Main technologies |
|---|---|---|---|
| [conformed-dimensions-scd2](projects/conformed-dimensions-scd2/) | **Every report uses the same customers, products and plants, with their full history**, even when they come from two SAP source systems. | Conformed Gold dimensions (Kimball) from one template and a shared library: business keys from control tables, SCD Type 2, the two SAP source systems harmonised field by field, text-language preference, -1 / -2 members, DQ checks | Fabric notebooks, PySpark, T-SQL metadata |
| [orchestration-dependency-layers](projects/orchestration-dependency-layers/) | **Loads run in the right order and in parallel, and a broken dimension stops the fact build** before wrong figures reach a report. | Dimension loads ordered in dependency layers from control tables, parallel inside a layer, a failure gate before the fact build; idempotent daily and incremental snapshots | Fabric data pipelines, PySpark, Delta `replaceWhere`, T-SQL |
| [metadata-driven-file-ingestion](projects/metadata-driven-file-ingestion/) | **Business teams' Excel files (budgets, targets, price lists) reach the platform by adding one row,** not by writing new code. | Files registered as control rows and loaded raw to Bronze by one reusable notebook per load group | Fabric data pipelines, PySpark, openpyxl, T-SQL |
| [near-real-time-sap-cdc](projects/near-real-time-sap-cdc/) | **Shop-floor figures from SAP every 12 minutes instead of the next morning,** without reprocessing what did not change. | SAP change data capture with a change gate at every layer: Silver only for tables whose Bronze version moved, Gold only when Silver changed; one log row per object and cycle, a health gate that fails the run, freshness statistics; the 20-minute SLA measured on the latency of cycles that carried new data, from T-SQL views over the run log (no Spark) | Fabric data pipelines, mirrored database, materialized lake views, PySpark, Direct Lake semantic model (TMDL), T-SQL |
| [sap-profitability-cost-mapping](projects/sap-profitability-cost-mapping/) | **Profitability figures stay right when column names change:** a cost line that had dropped to zero comes back, and the fix is proven to move nothing else. | A shared PySpark transformation picks the cost fields by SAP field code from control rows (empty = 0, missing = warning, two columns = error), margins built on them, and a before/after reconciliation, column by column and row by row, that must first find planted faults | Fabric notebooks and pipelines, PySpark, T-SQL control tables |
| [data-quality-monitoring](projects/data-quality-monitoring/) | **Wrong data is caught before the business sees it:** the run turns red, and every check keeps its result. | Data-quality checks as control rows, one stored result per check and run, freshness from the source age, a pipeline that fails when the data is wrong; table lineage and a permissions history | Fabric notebooks and pipelines, PySpark, Direct Lake semantic model (TMDL), T-SQL |
| [cicd-azure-devops-fabric](projects/cicd-azure-devops-fabric/) | **Changes reach production the same way every time:** reviewed, checked and released as one package to DEV, QA and PROD. | One artifact released to DEV, QA and PROD with stage values in a parameter file, pull-request checks, and the metadata database released in the same run; pipeline schedules switched per stage (off in git, on in QA) | Azure DevOps YAML pipelines, fabric-cicd, SqlPackage, Python |
| [cherry-pick-hotfix-promotion](projects/cherry-pick-hotfix-promotion/) | **One urgent fix reaches the next stage without redeploying the platform:** cherry-picked, reviewed, released to one workspace and proven in figures. | A promote branch built from the target with scope refusal, a one-workspace fabric-cicd release scope, a pre-release check of what would be published, and a before/after comparison with planted faults | Git, Azure DevOps YAML with approvals, fabric-cicd, Python |
| [platform-standards-linter](projects/platform-standards-linter/) | **Every team builds the same way:** written rules, and a tool that checks the ones a machine can check before review. | A written rule set, a linter for the rules a machine can check, a review checklist for the rest, and an additive fix to a shared procedure | Python, Fabric git format, TMDL, T-SQL |
| [synapse-to-fabric-migration](projects/synapse-to-fabric-migration/) | **A Synapse estate moves to Fabric in planned waves, with proof that the new results match the old.** | An inventory that grades every object, pipeline and notebook converters with a manual-review list, a dedicated-pool T-SQL compatibility check, parity on old vs new extracts; plus multi-tenant Microsoft Graph ingestion with tenant-scoped reads | Python, Fabric data pipelines and notebooks, Fabric Warehouse T-SQL, fabric-cicd, Microsoft Graph REST |
| [report-performance-tuning](projects/report-performance-tuning/) | **Slow Power BI pages made fast, with every figure proven unchanged.** | The real visual query from Performance Analyzer exports, slow and fast measures side by side, a value-band table built in Gold, and a guard that reports no speed-up unless the result rows match | Power BI semantic model (TMDL), DAX, Fabric notebook, Python, T-SQL |
| [pbir-front-end-test](projects/pbir-front-end-test/) | **Every report page checked before release:** fields, matrices, buttons, bookmarks and slicer combinations. | A test of a PBIR report against its TMDL model (every field exists, matrices bound, saved levels keyed right, buttons and bookmarks land), then a click-through plan of every tab, matrix level and slicer alone, in pairs and all together | Python, PBIR, TMDL |

Each project folder has its own README with what it shows, its files, how to run its tests and what it leaves out. [HOW_TO_READ.md](HOW_TO_READ.md) explains the names you will see (they are invented, because client work is confidential) and what each folder holds. [KIMBALL_REFERENCES.md](KIMBALL_REFERENCES.md) lists every technique from Kimball's framework that the projects use, with chapter and page.

## Running the tests

![How the tests run a Fabric notebook locally](diagrams/02_local_testing.svg)

The tests run locally on Windows with Python 3.8 to 3.11 and Java 8 or later. Local PySpark 3.5 crashes on Python 3.12 under Windows, so use an older Python.

1. From the repository root, create a virtual environment:

   ```
   py -3.8 -m venv .venv
   ```

2. Install the packages:

   ```
   .venv\Scripts\python -m pip install pyspark==3.5.3 pandas pytest openpyxl
   ```

3. Run every project's tests, each project in its own process:

   ```
   .venv\Scripts\python tools\run_all_tests.py
   ```

   It prints one summary line per test folder and exits with code 1 if any folder failed.

To run one project only:

```
.venv\Scripts\python -m pytest projects/<name>/tests
```

The tests need no Fabric workspace and no network. Notebook cells that only work inside Fabric start with `# fabric-only` and are skipped by the local loader in `tools/notebook_loader.py`.

## Importing into Fabric

- **Git format.** The items under each `fabric/` folder are stored in Fabric git format, as a workspace connected to git would store them: a `.platform` file plus the item definition.
- **Same-workspace references** between items, such as a pipeline calling a notebook, use the items' logicalIds, which git sync resolves in the target workspace.
- **Environment-specific IDs**, such as a lakehouse or a workspace outside the item's own workspace, are placeholders bound per environment by a fabric-cicd `parameter.yml`.
- **Local format check.** `tools/test_fabric_items.py` checks every item locally: the `.platform` file matches its folder, notebooks, pipelines and models parse, logicalIds are unique, and every reference points to an item in the repository or to a `parameter.yml` entry.

## Author

Allison Claramunt · [LinkedIn](https://www.linkedin.com/in/allison-claramunt/)

**Microsoft certifications** (verifiable on Microsoft Learn: select one to open it):

- [DP-700 Fabric Data Engineer Associate](https://learn.microsoft.com/api/credentials/share/en-us/allisonclaramunt/90BEC877D16CE47D?sharingId=3630E209AD0058FF)
- [DP-600 Fabric Analytics Engineer Associate](https://learn.microsoft.com/api/credentials/share/en-us/allisonclaramunt/FC4B2A03AA076EA3?sharingId=3630E209AD0058FF)
- [PL-300 Power BI Data Analyst Associate](https://learn.microsoft.com/api/credentials/share/en-us/allisonclaramunt/588320218D6B481E?sharingId=3630E209AD0058FF)
