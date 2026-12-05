# Hotfix promotion by cherry-pick, without a full redeploy

From my work: rebuilt from a hotfix I promoted to the test stage of a Microsoft Fabric platform for a manufacturer, by cherry-pick and with a release limited to one workspace, so nothing else on the platform was redeployed.

A self-contained project of a pattern I use in Microsoft Fabric data platforms. All names and data are fictitious.

## 1 At a glance

![A hotfix by cherry-pick: only the fix travels, only one workspace is released](diagrams/01_at_a_glance.svg)

- **Only the fix travels.** `build_promote_branch.py` starts a branch from the target stage's branch (`qa` or `prod`), never from `dev`, and cherry-picks only the listed hotfix commits with `-x`. A commit that touches a file outside the allowed scope is refused before any branch exists.
- **Only one workspace is released.** `release_scope.yml` limits the fabric-cicd release to one workspace folder. Orchestration (pipelines and their schedules) and semantic models are not touched, so whatever the target stage has there, including a fix made by hand, stays as it is.
- **Checked before and after.** `prerelease_check.py` lists what the release WOULD publish and stops it if an in-development item, a missing release file or a deletion is in the list. After the first data run, `compare_before_after.py` proves the fix arrived and nothing else moved, and first proves on four planted faults that it can tell.
- **People stay in charge.** A reviewer merges a one-commit pull request; two environment approvals gate the release and the comparison. [diagram.md](diagram.md) has the flow as a Mermaid chart.

## 2 Architecture

![Architecture: what lives in git, in Azure DevOps and in Fabric](diagrams/02_architecture.svg)

- **Git** has one branch per stage (`dev`, `qa`, `prod`) and one folder per workspace under `fabric/` (`process`, `orchestrate`), each with its own `parameter.yml`. `promote/<change>-to-<stage>` branches exist only for the time of a promotion.
- **Azure DevOps** runs `promote-hotfix.yml` by hand. The branch policy of `qa` and `prod` asks for one reviewer and forbids squash merges, so every copied commit keeps its `cherry picked from commit` line. The build service may create `promote/*` branches and nothing else.
- **Fabric** has one workspace per folder and stage. A hotfix release reaches the `process` workspace only.

## 3 How a run works

![promote-hotfix.yml: three stages, two approvals, and where a run stops](diagrams/03_pipeline_stages.svg)

- **PREPARE (steps 1 to 4):** local `dev` and target branches from the full history, the promote branch with the pull request text, the pre-release check against the target, then a normal push (never a force push). People open the pull request, review it and merge it.
- **RELEASE (steps 5 to 9), after the approval of `<stage>-hotfix-release`:** the promote branch must be in the target's history; the live item list of the target workspace is read through the Fabric REST API; the pre-release check runs again on the merged commit, now with that list; the Gold totals are saved; `deploy_scoped.py` publishes the one workspace folder.
- **VERIFY (steps 10 and 11), after the approval of `<stage>-hotfix-verify`,** given once the regular data run with the fix has finished: the comparison proves itself on its planted faults, then compares the totals before and after.
- **Any failed step ends the run before anything is published.** A refused commit or a failed check leaves no branch behind and no workspace changed.

## 4 Data model: the files that steer a promotion

![The files that steer a promotion, field by field](diagrams/04_control_files.svg)

- **`promote/hotfix_request.yml`** names the change, the source branch, the commits and the allowed paths. The pipeline passes the same values as flags.
- **`release/release_scope.yml`** has one block per stage: the workspace folder (fabric-cicd's `repository_directory`), the item types, the folder and item name patterns, optional `items_to_include`, `unpublish_orphans: false`, the in-development folders and the release files the run needs.
- **`checks/compare_rules.yml`** names the column the hotfix corrects (`material_cost`), the rows (`SYS_B`, one of the two SAP source systems), the columns built on it and the columns that must not move.
- **`data/`** holds fictitious totals per SAP system, fiscal year and currency type: before, after and a reference run, written by `sql/totals_snapshot.sql`.

## 5 Key logic

![build_promote_branch.py: every commit is checked before any branch exists](diagrams/05_promote_decisions.svg)

- **Every commit is checked before anything is created,** and every reason is reported at once: it exists, it is on `dev`, it is not a merge commit, the target does not hold it yet (also under another id, through `git cherry`), and every file it touches is inside the scope. Commits are applied oldest first, as on `dev`.
- **The result is checked too:** exactly the listed commits are new on the branch, every changed file is in scope and every copy names its original. A conflict or a wrong result rolls everything back: abort, delete the branch, restore the checkout (also a detached one, as on a build agent).

![prerelease_check.py: what WOULD be published, tested two independent ways](diagrams/06_prerelease_check.svg)

- **The publish list comes first.** The check applies fabric-cicd's filters in its order and prints every item as `changed by the hotfix` or `republished, same content`, and every left-out item with its reason.
- **In-development items are tested twice.** fabric-cicd matches the folder pattern against the item's folder path with a leading slash (`/InDevelopment`), so a pattern written as `^InDevelopment/` matches nothing. The check also tests each item's path directly, so such a pattern is caught before the release, not in the target workspace.
- **The release files are part of the check.** A stage branch that lacks the scripts or the `parameter.yml` the release reads is reported by name (`--ref origin/prod` checks a branch without checking it out), so the production path is ready before its first run.

![compare_before_after.py: the rules, and the four faults it must find first](diagrams/07_compare_rules.svg)

- **Five rules per closed period:** no key lost; what the fix must not touch did not move; the corrected value changed with the right sign; the margin moved by exactly that change; with a reference run, the value matches it within 0.1 %. The open period is only shown.
- **The self-test plants four faults** (not deployed, an untouched SAP system changed, the fix too small, rows lost) and passes only if each one is found by its own rule and the clean data has no FAIL.

## 6 Folder map

![Folder map: every file, and the step of the run that uses it](diagrams/08_folder_map.svg)

- **`promote/`**, **`release/`** and **`checks/`** hold the three scripts of the flow, each with the file that steers it. **`shared/`** holds the small settings reader (no PyYAML needed) and the git wrappers.
- **`fabric/`** holds two workspace folders in Fabric git format: [nb_transform_profitability](fabric/process/nb_transform_profitability.Notebook/notebook-content.py), the notebook the hotfix changes (SAP value fields found by their field code), an unchanged notebook, two drafts under `InDevelopment/`, and [pl_orchestrate_profitability](fabric/orchestrate/pl_orchestrate_profitability.DataPipeline/pipeline-content.json).
- **`pipelines/`** holds [promote-hotfix.yml](pipelines/promote-hotfix.yml); **`sql/`** the totals query.

## 7 How it is tested

![Tests: each module and what it proves](diagrams/09_tests.svg)

- **Run from the repository root:**

  ```
  .venv\Scripts\python -m pytest projects/cherry-pick-hotfix-promotion/tests
  ```

- **Real git, in a temp folder.** The tests build a small repository with `dev`, `qa` and `prod`, commit a hotfix, a change in orchestration and a draft, and run the real cherry-picks, refusals, a conflict and a push to a bare remote. Git runs with an empty configuration, so local settings never change a result.
- **The scripts also run on their own,** for example `python checks/compare_before_after.py --self-test` or `python release/prerelease_check.py --stage QA`.

## Kimball's framework in this project

The promotion follows Kimball and Ross, *The Data Warehouse Toolkit*, 3rd edition (Wiley, 2013). Each row names the technique, where this project applies it and the passage it rests on. All the book references of the portfolio are in [KIMBALL_REFERENCES.md](../../KIMBALL_REFERENCES.md).

| Technique | Where in this project | The Data Warehouse Toolkit (3rd ed.) |
|---|---|---|
| Version migration (ETL subsystem 26) | The fix goes from `dev` to `qa` before `prod`, and the pre-release check proves the release files exist on a stage branch before its first run. A deliberate deviation for a hotfix: the book migrates a complete version, here only the fix travels and only one workspace is released | Ch. 19, p. 488: "...the deployment script tested on the test environment." |
| Version control system (ETL subsystem 25) | One branch per stage; every copy keeps its `cherry picked from commit` line, `git cherry` finds a fix the target already holds, and the pre-release check marks each item `changed by the hotfix` or `republished, same content` | Ch. 19, p. 488: "It should support source comparisons to reveal differences between versions." |
| Data quality screens (ETL subsystem 4) | `compare_before_after.py`: business rules on the Gold totals per closed period (no key lost, frozen columns unchanged, the margin moved by exactly the fix), and a 0.1 % threshold against a reference run | Ch. 19, p. 458: "...aggregate threshold data quality checks..." |

## 8 What it does not cover

- **No live run from this folder.** The pipeline, the Fabric REST call and the SQL query are not run against a tenant here; fabric-cicd is replaced by a recording fake in the tests. The filters follow fabric-cicd's documented arguments (`item_type_in_scope`, `item_name_exclude_regex`, `folder_path_exclude_regex`, `items_to_include`); check them against the version you install.
- **One workspace folder per hotfix.** A fix that spans workspaces (a notebook and the model that reads it) needs one scope per folder, released in order.
- **Not shown:** the full release (whole merge into a stage, every workspace) that a hotfix complements, tagging and versioning of promoted commits, and the rollback (a revert pull request of the merge, then the same scoped release).
