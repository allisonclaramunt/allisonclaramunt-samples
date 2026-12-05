# CI/CD and release management for Microsoft Fabric (DEV, QA, PROD)

One commit, checked on its pull request, released as one artifact to DEV, QA and PROD, with the metadata database (the control tables that drive every load) in the same release.

From my work: rebuilt from the release process I owned for a European manufacturer's Fabric platform: a production release of 980 commits, and the first automated release to the test environment of the metadata database that drives every load.

Client code and data are confidential, so every name, number and row here is invented.

## 1 At a glance

![Release flow: one commit from a feature branch to PROD](diagrams/01_release_flow.svg)

- **One commit, three stages.** `cd-release.yml` builds one artifact per merge into `main` and deploys that same artifact to DEV, then QA, then PROD. PROD waits for the approval set on the Azure DevOps environment `fabric-prod`.
- **Checks on every pull request.** `ci-validate.yml`, started by the branch policy of `main`, proves without any secret that item definitions parse, names follow the rules (`nb_`, `pl_`, `sm_`, lower-case snake case, displayName = folder name), no ID escapes `parameter.yml`, and `parameter.yml` has a DEV, QA and PROD value for every entry.
- **No person in the release.** Every step runs as a service principal. Its secret sits in Key Vault and reaches the job through a Key Vault-linked variable group, mapped into environment variables. No secret is in git.
- This folder plays the role of a repository root: a minimal Fabric deploy payload, the stage values, the pipelines, the release scripts of the metadata database, and the tests. [diagram.md](diagram.md) has the flow as a Mermaid chart.

## 2 Architecture

![Architecture: what lives in git, in Azure DevOps and in Fabric](diagrams/07_architecture.svg)

- **Git** holds the feature branches, `main` (changes only through a green, reviewed pull request) and `config-export`, the dated history of the config rows.
- **Azure DevOps** holds the three pipelines, one environment per stage (`fabric-dev`, `fabric-qa`, `fabric-prod`), one variable group per stage (`vg-release-<stage>`, linked to Key Vault) and the service connection of the SQL steps.
- **Fabric** has one set per stage: an items workspace (`nb_hello_gold`, `pl_daily_load`), the data workspace with `lh_gold`, and the metadata database `sqldb_meta`.

## 3 How a run works

![cd-release.yml: the steps of each stage, in execution order](diagrams/02_pipeline_stages.svg)

- **BUILD, once per merge (steps 1 to 4):** the checks and unit tests on the merged commit, `dotnet build` of `sqldb_meta.dacpac`, then one artifact `release` with `fabric/`, `deploy/` and `sql/release/`.
- **Every stage, in order (steps 5 to 13):** download that artifact, install the tools, back up the control rows stamped with the release id, preview the schema change, publish it, merge the config rows (idempotent MERGE), publish the Fabric items, then the post-deployment checks: every released item exists in the stage's workspace (Fabric REST API), and no config table is empty, holds a DEV value outside DEV or a broken accent.
- **A failed step fails its stage,** and the later stages never start. The control rows from before the release stay in the stage's `meta_backup` copy.

![Release of the metadata database (control tables) inside each stage](diagrams/03_config_release.svg)

- **The publish profile never drops what the stage owns.** `DropIndexesNotInSource=False`: the platform creates some indexes by itself in one stage only; planning their drop can break the release, even the preview, and would undo that tuning. `BlockOnPossibleDataLoss=True` stops a change that could lose config rows. Users, logins, permissions and credentials never travel.

## 4 Data model and control tables

![Data model: the control tables, their copies and the files that steer a release](diagrams/04_data_model.svg)

- **`meta.load_table` and `meta.column_map`** (schema `meta`, owned by `dbo`) are the control tables: their rows tell `pl_daily_load` what to load. `release_scope = 'RELEASE'` rows travel to QA and PROD; `'DEV'` rows (the default) stay in DEV. `last_load_utc` is each stage's own load state and is never released.
- **What the release makes:** `meta_backup.<table>_<release_id>` before any change; `dbo.release_marker` in `lh_gold`, one row per notebook run; and every Monday `weekly-config-export.yml` writes the control tables to sorted UTF-8 CSV files on the `config-export` branch, committed only when a row changed.
- **Stage values in two files:** `deploy/parameter.yml` (fabric-cicd `find_replace`: data workspace, `lh_gold`, its SQL endpoint ID and host, items workspace as `$workspace.id`, and the schedule of `pl_daily_load`) and `deploy/environments.yml` (target workspace and item exclusions per stage).

## 5 Key logic

![Stage values: how one DEV item file gets its QA and PROD values](diagrams/08_parameter_binding.svg)

- **The item files hold the DEV IDs,** as the git-synced DEV workspace stores them. At release, fabric-cicd swaps each `find_value` for the stage's value, and swaps logicalIds (item to item) for the deployed item's ID.
- **Selective release by item name.** `environments.yml` lists the names a stage leaves out. When nothing is excluded, `deploy.py` passes `^$`, a pattern that matches no item, never an empty one: an empty pattern matches every item, and on older fabric-cicd versions it silently turns off the orphan cleanup.

![find_hardcoded_ids.py: may this ID stay in an item file?](diagrams/09_hardcoded_id_check.svg)

- **No ID escapes the parameter file.** A GUID in an item file passes only as a `find_value` of `parameter.yml` or the logicalId of an item of this folder. Anything else is reported with file and line, because it would reach QA and PROD still pointing at DEV.
- **The MERGE is safe to run twice.** It matches each row on its business key, never on an identity value that differs per stage, updates a row only when a value differs, inserts missing rows, never deletes and never touches `last_load_utc`, so a release never triggers full reloads.

![Schedules per stage: one switched-off file in git, a pair of values per stage](diagrams/10_schedules_per_stage.svg)

- **A schedule is an item file too, so it gets a value per stage.** `pl_daily_load.DataPipeline/.schedules` reaches DEV through the git sync and QA and PROD through the release. One value for all would make DEV and QA run the same nightly extraction against the same SAP system at the same hour. So I commit the schedule switched off, and two `find_replace` rules in `parameter.yml` switch it on for QA only: the nightly load runs once, where it is needed. PROD goes on when it goes live there, with one value in each rule.
- **Two regex rules, one per field.** With `is_regex`, fabric-cicd replaces only what the pattern's capture group matched, and only in the files the filters name (`item_type`, `item_name`, `file_path: "**/.schedules"`). The patterns accept `true|false` and `UserEnabled|UserDisabled`, so the rules still work if someone commits the schedule switched on.
- **Two fields that always travel as a pair.** Fabric validates `enabled` and `enabledControlType` together: `true` goes with `UserEnabled`, `false` with `UserDisabled`. So the file in git holds `false` + `UserDisabled`, and the second rule gives every stage the matching control type, which keeps the DEV git sync and every release valid. [deploy/schedule_rules.py](deploy/schedule_rules.py) applies both rules per stage, and the tests check the pair for DEV, QA and PROD.

## 6 Folder map

![Folder map: every folder and file, and when a run uses it](diagrams/05_folder_map.svg)

- **`fabric/`** holds the deploy payload: [nb_hello_gold](fabric/nb_hello_gold.Notebook/notebook-content.py) and [pl_daily_load](fabric/pl_daily_load.DataPipeline/pipeline-content.json), which calls the notebook by its logicalId and has a daily schedule committed switched off ([.schedules](fabric/pl_daily_load.DataPipeline/.schedules)).
- **`deploy/`** and **`checks/`** hold the release scripts ([deploy.py](deploy/deploy.py): `FabricWorkspace` + `publish_all_items` + `unpublish_all_orphan_items`; [schedule_rules.py](deploy/schedule_rules.py): the schedule rules per stage and the pair check) and the CI checks with their shared reader `fabric_repo.py`, standard library only.
- **`pipelines/`** and **`sql/`** hold the Azure DevOps pipelines and the database project of `sqldb_meta` (the control tables) with its three release scripts and publish profile.

## 7 How it is tested

![Tests: each module, what it proves and the fake data it uses](diagrams/06_tests.svg)

- **Run from the repository root:**

  ```
  .venv\Scripts\python -m pytest projects/cicd-azure-devops-fabric/tests
  ```

- **Pure Python:** no Spark, no Fabric, no network and no YAML library. fabric-cicd and azure-identity are mocked; the pipeline files are read as text.
- **Six modules:** the hard-coded ID check, the parameter coverage, the names and item definitions, the release script, the pipeline files, and the schedules per stage (DEV off, QA on, PROD off, every pair valid, one rule alone reported).
- **The CI checks also run as scripts** from this folder, for example `python checks/find_hardcoded_ids.py fabric deploy/parameter.yml`, or `python deploy/schedule_rules.py fabric/pl_daily_load.DataPipeline deploy/parameter.yml QA` to see the schedule a stage would get.

## Kimball's framework in this project

The release process follows Kimball and Ross, *The Data Warehouse Toolkit*, 3rd edition (Wiley, 2013). Each row names the technique, where this project applies it and the passage it rests on. All the book references of the portfolio are in [KIMBALL_REFERENCES.md](../../KIMBALL_REFERENCES.md).

| Technique | Where in this project | The Data Warehouse Toolkit (3rd ed.) |
|---|---|---|
| Version migration (ETL subsystem 26) | One artifact per merge goes to DEV, then QA, then PROD; `deploy/parameter.yml` binds every stage's IDs and connections in one place, and the schema change is previewed before it is published | Ch. 19, p. 488: "...a single interface for setting connection information for the entire version." |
| Version control system (ETL subsystem 25) | Every item, the database project of the control tables and the release scripts are in git; every Monday the control rows themselves are written to the `config-export` branch, so their history is in git too | Ch. 19, p. 488: "...archiving and recovering all the logic and metadata of the ETL pipeline." |
| Backup system (ETL subsystem 23) | Before any change, each stage copies its control tables to `meta_backup.<table>_<release_id>`, so a failed release can go back to the rows it found | Ch. 19, p. 485: "...allow the data warehouse to get back to work after a failure." |
| Security system (ETL subsystem 32) | No person in the release: a service principal runs every step, its secret stays in Key Vault, and PROD waits for an approval on its environment | Ch. 19, p. 493: "...the production warehouse should be strictly controlled." |

## 8 What it does not cover

- **No infrastructure as code, one credential type.** There is no Bicep or Terraform: workspaces, Key Vault, variable groups, service connections and environment approvals are assumed to exist and are set up by hand. Authentication is a service principal with a client secret from Key Vault; workload identity federation is not used.
- **Not a full platform, not run here.** One notebook and one pipeline, no semantic model and no reports; the database project only holds the two control tables. The pipelines and the SQL scripts were not run against a live Fabric tenant from this folder; the tests check their structure, not a live run.
- **One branch.** `cd-release.yml` deploys from `main` through three stages; a branch per environment is not shown.
- **One schedule per file.** A `find_replace` rule changes every schedule of a `.schedules` file. To switch one schedule out of several, or to give a stage another time, fabric-cicd's `key_value_replace` (JSONPath) is the tool; it is not shown.
- **Other release topics left out:** a merge runbook for a long-lived production branch, a procedure that releases a whole load group, moving item ownership to the service principal, a separate environment for Fabric runtime upgrades, and test runs of every deployed pipeline before a release.
