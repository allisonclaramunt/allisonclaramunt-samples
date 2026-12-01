# Sample: CI/CD and release management for Microsoft Fabric (DEV, QA, PROD)

A self-contained sample of a pattern I use in Microsoft Fabric data platforms. All names and data are fictitious.

This folder plays the role of a repository root. It holds a minimal Fabric deploy payload, the stage values that turn DEV references into QA and PROD ones, the Azure DevOps pipelines that check and release it, the release scripts of the metadata database, and the tests of the checks and of the release script.

See [diagram.md](diagram.md) for the flow as a Mermaid chart, and the diagrams below.

## Diagrams

![Release flow](diagrams/01_release_flow.svg)

One commit goes from a pull request through the CI checks to main, then the same artifact goes to DEV, QA and, after a named approver, PROD, always as the release service principal.

![Pipeline stages](diagrams/02_pipeline_stages.svg)

The steps of `cd-release.yml` in execution order: the BUILD stage, then the stage template that DEV, QA and PROD each run, with the failure path of every step.

![Config release](diagrams/03_config_release.svg)

The configuration database part of each stage: backup, preview, publish with the profile, idempotent merge and post-release checks, and why the profile keeps `DropIndexesNotInSource=False`.

## What it shows

- **One commit, three stages.** `cd-release.yml` builds one artifact per merge into `main` and deploys that same artifact to DEV, then QA, then PROD. PROD waits for the approval set on the Azure DevOps environment `fabric-prod`.
- **Stage values in one file.** The item files hold the DEV IDs, as the git-synced DEV workspace stores them. `deploy/parameter.yml` (fabric-cicd `find_replace`) gives each one its QA and PROD value.
- **Checks on every pull request.** `ci-validate.yml`, started by the branch policy of `main`, proves four things without any secret:
  - item definitions parse;
  - item names follow the rules (`nb_`, `pl_`, `sm_`, lower-case snake case, displayName = folder name);
  - no ID in an item file escapes `parameter.yml`;
  - `parameter.yml` has a DEV, QA and PROD value for every entry.
- **Config database in the same release.** Each stage runs these steps in order:
  1. back up the config rows, stamped with the release id;
  2. preview the schema change;
  3. publish it with a profile that never drops what the stage owns;
  4. merge the config rows with an idempotent MERGE;
  5. publish the Fabric items;
  6. run the post-deployment checks.
- **Selective release by item name.** `environments.yml` lists the names a stage leaves out. When nothing is excluded, `deploy.py` passes a pattern that matches no item (`^$`), never an empty one: an empty pattern matches every item.
- **Config history in git.** `weekly-config-export.yml` writes the config tables to sorted UTF-8 CSV files every Monday and commits them to the `config-export` branch when a row changed.
- **No person in the release.** Every step runs as a service principal. Its secret sits in Key Vault and reaches the job through a Key Vault-linked variable group, mapped into environment variables. No secret is in git.

## Layout

| Path | What it is |
|---|---|
| `fabric/nb_hello_gold.Notebook/` | A notebook whose default lakehouse holds DEV IDs |
| `fabric/pl_daily_load.DataPipeline/` | A pipeline with DEV workspace, SQL endpoint ID and host; it calls the notebook by its logicalId |
| `deploy/parameter.yml` | `find_replace` entries: data workspace, `lh_gold`, its SQL endpoint ID and host, items workspace (`$workspace.id`) |
| `deploy/environments.yml` | Target workspace and item exclusions per stage |
| `deploy/deploy.py` | Release entry point: `FabricWorkspace` + `publish_all_items` + `unpublish_all_orphan_items` |
| `deploy/post_deploy_check.py` | Every released item exists in the stage's workspace (Fabric REST API) |
| `deploy/fabric_release_config.py` | Stage settings reader and the service-principal credential |
| `checks/` | The CI checks: `check_item_definitions.py`, `check_item_names.py`, `find_hardcoded_ids.py`, `check_parameter_coverage.py`, and their shared reader `fabric_repo.py` |
| `pipelines/ci-validate.yml` | Pull-request validation |
| `pipelines/cd-release.yml` + `templates/release-stage.yml` | BUILD, then DEV, QA, PROD, each a deployment job |
| `pipelines/weekly-config-export.yml` | Scheduled export of the config rows to git |
| `sql/sqldb_meta.sqlproj`, `sql/schema/` | Database project of `sqldb_meta`: schema `meta`, `meta.load_table`, `meta.column_map` |
| `sql/release/sqldb_meta.publish.xml` | SqlPackage profile: `DropIndexesNotInSource=False`, `BlockOnPossibleDataLoss=True`, no users or permissions |
| `sql/release/00_backup_config_rows.sql` | Copies the config tables to `meta_backup.<table>_<release_id>` before any change |
| `sql/release/10_config_rows_merge.sql` | Idempotent MERGE of the rows that travel; never deletes, never touches the stage's load state |
| `sql/release/20_post_release_checks.sql` | Read-only checks: DEV values left in QA or PROD, broken accents, empty config tables |
| `tests/` | pytest, pure Python |

## Run the tests

From the repository root:

```
.venv\Scripts\python -m pytest samples/cicd-azure-devops-fabric/tests
```

The tests need no Spark, no Fabric, no network and no YAML library. They cover:

- the ID scanner: it flags a planted GUID with file and line, and ignores parameterised IDs and logicalIds;
- parameter coverage: it fails when PROD is missing, a value is empty, or a find_value is listed twice;
- naming rules: valid and invalid names, displayName against folder name;
- item definitions: broken JSON, a missing notebook header, a shared logicalId;
- `deploy.py` with fabric-cicd and azure-identity mocked:
  - the workspace, stage name, folder and credential per stage;
  - the exclusion pattern;
  - a missing secret stops the release before anything is published;
- the post-deployment check: continuation pages, missing and excluded items;
- the pipeline files, read as text:
  - stages in the order BUILD, DEV, QA, PROD, each with its own environment and variable group;
  - the step order inside a stage;
  - the weekly cron;
  - the publish profile values;
  - the MERGE never deletes.

The CI checks also run as scripts from this folder, for example `python checks/find_hardcoded_ids.py fabric deploy/parameter.yml`.

## What this sample does not cover

- **No infrastructure as code.** There is no Bicep or Terraform: workspaces, Key Vault, variable groups, service connections and environment approvals are assumed to exist and are set up by hand.
- **Credential type.** Authentication is a service principal with a client secret from Key Vault. The sample does not use workload identity federation.
- **Not a full platform.** One notebook and one pipeline, no semantic model and no reports. The database project only holds the two config tables.
- **Not run here.** The pipelines and the SQL scripts were not run against a live Fabric tenant from this folder; the tests check their structure, not a live run.
- **Other release topics left out:**
  - a merge runbook for a long-lived production branch;
  - a procedure that releases a whole load group;
  - moving item ownership to the service principal;
  - a separate environment for Fabric runtime upgrades;
  - test runs of every deployed pipeline before a release.
- **One branch.** `cd-release.yml` deploys from `main` through three stages; a branch per environment is not shown.
