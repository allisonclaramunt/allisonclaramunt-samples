# Sample: CI/CD and release management for Microsoft Fabric (DEV, QA, PROD)

One commit, checked on its pull request, released as one artifact to DEV, QA and PROD, with the config database in the same release.

A self-contained sample of a pattern I use in Microsoft Fabric data platforms. All names and data are fictitious.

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
- **Every stage, in order (steps 5 to 13):** download that artifact, install the tools, back up the config rows stamped with the release id, preview the schema change, publish it, merge the config rows (idempotent MERGE), publish the Fabric items, then the post-deployment checks: every released item exists in the stage's workspace (Fabric REST API), and no config table is empty, holds a DEV value outside DEV or a broken accent.
- **A failed step fails its stage,** and the later stages never start. The config rows from before the release stay in the stage's `meta_backup` copy.

![Release of the configuration database inside each stage](diagrams/03_config_release.svg)

- **The publish profile never drops what the stage owns.** `DropIndexesNotInSource=False`: the platform creates some indexes by itself in one stage only; planning their drop can break the release, even the preview, and would undo that tuning. `BlockOnPossibleDataLoss=True` stops a change that could lose config rows. Users, logins, permissions and credentials never travel.

## 4 Data model and configuration

![Data model: the config tables, their copies and the files that steer a release](diagrams/04_data_model.svg)

- **`meta.load_table` and `meta.column_map`** (schema `meta`, owned by `dbo`) hold the config rows. `release_scope = 'RELEASE'` rows travel to QA and PROD; `'DEV'` rows (the default) stay in DEV. `last_load_utc` is each stage's own load state and is never released.
- **What the release makes:** `meta_backup.<table>_<release_id>` before any change; `dbo.release_marker` in `lh_gold`, one row per notebook run; and every Monday `weekly-config-export.yml` writes the config tables to sorted UTF-8 CSV files on the `config-export` branch, committed only when a row changed.
- **Stage values in two files:** `deploy/parameter.yml` (fabric-cicd `find_replace`: data workspace, `lh_gold`, its SQL endpoint ID and host, items workspace as `$workspace.id`) and `deploy/environments.yml` (target workspace and item exclusions per stage).

## 5 Key logic

![Stage values: how one DEV item file gets its QA and PROD values](diagrams/08_parameter_binding.svg)

- **The item files hold the DEV IDs,** as the git-synced DEV workspace stores them. At release, fabric-cicd swaps each `find_value` for the stage's value, and swaps logicalIds (item to item) for the deployed item's ID.
- **Selective release by item name.** `environments.yml` lists the names a stage leaves out. When nothing is excluded, `deploy.py` passes `^$`, a pattern that matches no item, never an empty one: an empty pattern matches every item, and on older fabric-cicd versions it silently turns off the orphan cleanup.

![find_hardcoded_ids.py: may this ID stay in an item file?](diagrams/09_hardcoded_id_check.svg)

- **No ID escapes the parameter file.** A GUID in an item file passes only as a `find_value` of `parameter.yml` or the logicalId of an item of this folder. Anything else is reported with file and line, because it would reach QA and PROD still pointing at DEV.
- **The MERGE is safe to run twice.** It matches each row on its business key, never on an identity value that differs per stage, updates a row only when a value differs, inserts missing rows, never deletes and never touches `last_load_utc`, so a release never triggers full reloads.

## 6 Folder map

![Folder map: every folder and file, and when a run uses it](diagrams/05_folder_map.svg)

- **`fabric/`** holds the deploy payload: [nb_hello_gold](fabric/nb_hello_gold.Notebook/notebook-content.py) and [pl_daily_load](fabric/pl_daily_load.DataPipeline/pipeline-content.json), which calls the notebook by its logicalId.
- **`deploy/`** and **`checks/`** hold the release scripts ([deploy.py](deploy/deploy.py): `FabricWorkspace` + `publish_all_items` + `unpublish_all_orphan_items`) and the CI checks with their shared reader `fabric_repo.py`, standard library only.
- **`pipelines/`** and **`sql/`** hold the Azure DevOps pipelines and the database project of `sqldb_meta` with its three release scripts and publish profile.

## 7 How it is tested

![Tests: each module, what it proves and the fake data it uses](diagrams/06_tests.svg)

- **Run from the repository root:**

  ```
  .venv\Scripts\python -m pytest samples/cicd-azure-devops-fabric/tests
  ```

- **Pure Python:** no Spark, no Fabric, no network and no YAML library. fabric-cicd and azure-identity are mocked; the pipeline files are read as text.
- **The CI checks also run as scripts** from this folder, for example `python checks/find_hardcoded_ids.py fabric deploy/parameter.yml`.

## 8 What it does not cover

- **No infrastructure as code, one credential type.** There is no Bicep or Terraform: workspaces, Key Vault, variable groups, service connections and environment approvals are assumed to exist and are set up by hand. Authentication is a service principal with a client secret from Key Vault; workload identity federation is not used.
- **Not a full platform, not run here.** One notebook and one pipeline, no semantic model and no reports; the database project only holds the two config tables. The pipelines and the SQL scripts were not run against a live Fabric tenant from this folder; the tests check their structure, not a live run.
- **One branch.** `cd-release.yml` deploys from `main` through three stages; a branch per environment is not shown.
- **Other release topics left out:** a merge runbook for a long-lived production branch, a procedure that releases a whole load group, moving item ownership to the service principal, a separate environment for Fabric runtime upgrades, and test runs of every deployed pipeline before a release.
