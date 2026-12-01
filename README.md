# Microsoft Fabric data engineering samples

Eight self-contained samples of patterns I use when building data platforms on Microsoft Fabric: conformed dimensions, metadata-driven orchestration and ingestion, near-real-time SAP change data capture, data-quality monitoring, CI/CD, platform standards and a simulated Synapse-to-Fabric migration. Each sample holds Fabric items in git format, T-SQL for a metadata database, small fake SAP-shaped data, diagrams and pytest tests that run the logic locally. All names and data are fictitious.

## Start here

1. **The overview below** shows where each sample sits on a Microsoft Fabric platform.
2. **Pick a sample** from the table and open its README: every section starts with a diagram (at a glance, architecture, how a run works, data model, key logic, folder map, tests), so you can follow it without reading the code.
3. **Run the tests** if you want to see it work: no Fabric workspace needed.

![What every sample folder holds](diagrams/01_sample_anatomy.svg)

## How the samples fit together

![Where each sample sits on a Microsoft Fabric data platform](diagrams/00_overview.svg)

Every sample's own README opens with its diagrams: at a glance, architecture, the run step by step, the data model, the key logic, the folder map and the tests.

## Samples

| Sample | Pattern | Main technologies |
|---|---|---|
| [conformed-dimensions-scd2](samples/conformed-dimensions-scd2/) | Conformed Gold dimensions from a template and a shared library: business keys from config, SCD Type 2, two source systems harmonised field by field, text-language preference, -1 / -2 members, DQ checks | Fabric notebooks, PySpark, T-SQL metadata |
| [orchestration-dependency-layers](samples/orchestration-dependency-layers/) | Dimension loads ordered in dependency layers from config, parallel inside a layer, a failure gate before the fact build; idempotent daily and incremental snapshots | Fabric data pipelines, PySpark, Delta `replaceWhere`, T-SQL |
| [data-quality-monitoring](samples/data-quality-monitoring/) | Data-quality checks as config rows, one stored result per check and run, freshness from the source age, a pipeline that fails when the data is wrong; table lineage and a permissions history | Fabric notebooks and pipelines, PySpark, Direct Lake semantic model (TMDL), T-SQL |
| [metadata-driven-file-ingestion](samples/metadata-driven-file-ingestion/) | Excel files registered as config rows and loaded raw to Bronze by one reusable notebook per load group; a new file is a new row, not new code | Fabric data pipelines, PySpark, openpyxl, T-SQL |
| [near-real-time-sap-cdc](samples/near-real-time-sap-cdc/) | SAP change data capture refreshed every 12 minutes, with a change gate at every layer: Silver only for tables whose Bronze version moved, Gold only when Silver changed; one log row per object and cycle, a health gate that fails the run, freshness statistics | Fabric data pipelines, mirrored database, materialized lake views, PySpark, Direct Lake semantic model (TMDL), T-SQL |
| [cicd-azure-devops-fabric](samples/cicd-azure-devops-fabric/) | One artifact released to DEV, QA and PROD with stage values in a parameter file, pull-request checks, and the metadata database released in the same run | Azure DevOps YAML pipelines, fabric-cicd, SqlPackage, Python |
| [platform-standards-linter](samples/platform-standards-linter/) | A written rule set, a linter for the rules a machine can check, a review checklist for the rest, and an additive fix to a shared procedure | Python, Fabric git format, TMDL, T-SQL |
| [synapse-to-fabric-migration](samples/synapse-to-fabric-migration/) | A simulated Synapse workspace moved to Fabric in waves: an inventory that grades every object, pipeline and notebook converters with a manual-review list, a dedicated-pool T-SQL compatibility check, parity on old vs new extracts; plus multi-tenant Microsoft Graph ingestion with tenant-scoped reads | Python, Fabric data pipelines and notebooks, Fabric Warehouse T-SQL, fabric-cicd, Microsoft Graph REST |

Each sample folder has its own README with what it shows, its files, how to run its tests and what it leaves out. [CONVENTIONS.md](CONVENTIONS.md) describes the layout and the rules the samples follow.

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

3. Run every sample's tests, each sample in its own process:

   ```
   .venv\Scripts\python tools\run_all_tests.py
   ```

   It prints one summary line per test folder and exits with code 1 if any folder failed.

To run one sample only:

```
.venv\Scripts\python -m pytest samples/<name>/tests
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
