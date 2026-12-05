# Platform architecture rules

The rules for a Microsoft Fabric platform with a Medallion layout (`lh_bronze`, `lh_silver`, `lh_gold`), a metadata database (`sqldb_meta`, schema `meta`) and semantic models on Gold.

**How to use this file**

- **Read it before designing.** A design that breaks a rule names the rule and the reason in its review.
- **Change it here first.** A new rule, or a sharper one, lands in this file before it lands in code.
- **Check column.** `automated` means [tools/lint_platform.py](../tools/lint_platform.py) checks it on every change; `review` means a person checks it with [the review checklist](../reviews/review_checklist.md). Some rules are both.

**Areas**

| Area | Prefix | Rules |
|---|---|---|
| [Layers](#1-layers) | LAY | 5 |
| [Naming](#2-naming) | NAM | 3 |
| [Keys and members](#3-keys-and-members) | KEY | 3 |
| [History](#4-history) | HIS | 3 |
| [Control tables and metadata](#5-control-tables-and-metadata) | CFG | 4 |
| [Quality](#6-quality) | DQ | 3 |
| [Orchestration](#7-orchestration) | ORC | 4 |
| [Deployment](#8-deployment) | DEP | 3 |

## 1. Layers

| ID | Rule | Why | Check |
|---|---|---|---|
| LAY-01 | Bronze lands the whole source table: every row and every column, with no row filter in the load control table. | A filter chosen for one product hides rows from every other product, and nobody can see what was left out. | automated |
| LAY-02 | Silver only renames columns, from the column map. No joins, no filters, no derived columns. | Silver stays a faithful, readable copy of the source, so any product can build on it. | review |
| LAY-03 | Selection, joins and business logic live only in Gold. | One place to read the logic, test it and change it. | review |
| LAY-04 | Semantic models hold no calculated columns. Every column is built in Gold. | A calculated column is logic outside Gold: it is not tested, not reused and slows refresh. | automated |
| LAY-05 | Semantic models and reports read Gold only. | Reports never depend on the shape of a raw source table. | review |

## 2. Naming

| ID | Rule | Why | Check |
|---|---|---|---|
| NAM-01 | Item names are lowercase snake case with a type prefix: `nb_<verb>_<thing>`, `pl_<verb>_<thing>`, `sm_<domain>`, `lh_<layer>`. The display name equals the folder name. | Names sort and search predictably, and deployment rules can match items by name. | automated |
| NAM-02 | Silver column names are the destination names of the column map. Joins use those names, never the source's technical names. | One name per column across the platform; a reader never has to translate. | review |
| NAM-03 | Business keys are named `<entity>_code`; surrogate keys `sk_<entity>`. | The role of a key is visible from its name. | review |

## 3. Keys and members

| ID | Rule | Why | Check |
|---|---|---|---|
| KEY-01 | Every dimension has two reserved members: `-1` "Unknown" (a value should exist but was not found) and `-2` "Not assigned" (the source says there is none). | Facts never lose rows to an inner join, and a reader can tell a data gap from a real "none". | review |
| KEY-02 | Facts carry a surrogate key for every dimension. A failed lookup becomes `-1` or `-2`, never NULL. | Relationships in the model stay complete and totals add up. | review |
| KEY-03 | Each Gold table states its grain in its header, and a uniqueness check on that grain is registered. | A duplicate is found on the day it appears, not when a total looks wrong. | review |

## 4. History

| ID | Rule | Why | Check |
|---|---|---|---|
| HIS-01 | Master data keeps versions (`valid_from`, `valid_to`, `is_current`). The surrogate key names a version; the member key names the member. | Facts can be reported as they were or as they are now. | review |
| HIS-02 | Texts and descriptions read the current version, unless the business asks for history. | Labels stay stable in reports; history is kept where it matters. | review |
| HIS-03 | History is never rewritten in place. A correction is a new version. | Past reports can be reproduced. | review |

## 5. Control tables and metadata

| ID | Rule | Why | Check |
|---|---|---|---|
| CFG-01 | Changes to shared assets (the metadata database, shared notebooks, shared pipelines) are additive: add rows or new objects; never edit or delete what other products use. | A change made for one product must not break another. | review |
| CFG-02 | Each source table has exactly one owner pipeline in the load control table. | Two owners load the same table twice or race each other; no owner means nobody loads it. | automated |
| CFG-03 | Every write script checks which database it runs on and carries its own rollback. | A script run against the wrong environment stops before it changes anything, and every change can be undone. | review |
| CFG-04 | A shared procedure reads every driver table that can register a table (batch and intraday alike). | A table registered through one path only must not be silently skipped. | review |

## 6. Quality

| ID | Rule | Why | Check |
|---|---|---|---|
| DQ-01 | Every active Gold table has at least one active, registered data-quality check. | A table without a check can go wrong without anybody noticing. | automated |
| DQ-02 | Parity between an old and a new build is proven by query (row counts, key sets, value differences), never by eye. | A screenshot shows that numbers look alike; a query shows that they are alike. | review |
| DQ-03 | Hand-written value lists live in one control table, not in notebook code. | Changing a list is a control-row change, and other products can reuse it. | review |

## 7. Orchestration

| ID | Rule | Why | Check |
|---|---|---|---|
| ORC-01 | One table, one writer: a target table is written by one pipeline in one workspace. | With two writers the last one wins, and the table changes overnight without a code change. | review |
| ORC-02 | Merges across source systems run after every Silver load of the run, never inside the per-table loop. | Inside the loop a merge can run before the other system's table is ready. | review |
| ORC-03 | Every branch of a pipeline has a failure path that logs, and a run sends one notification. | A failed branch is never silent, and people are not flooded with e-mails. | review |
| ORC-04 | Schedules pass parameters to one pipeline; a pipeline is never copied to change a parameter. | One definition to fix, test and deploy. | review |

## 8. Deployment

| ID | Rule | Why | Check |
|---|---|---|---|
| DEP-01 | No environment IDs inside items. A GUID in an item file is an all-zero placeholder (`00000000-0000-0000-0000-…`); real IDs come from deployment parameters. | An item that holds a development ID reaches test and production still pointing at development. | automated |
| DEP-02 | Every item reaches test and production through git and the release pipeline, never by hand. | What runs in production is what was reviewed. | review |
| DEP-03 | Retire by renaming first, delete last. | A rename can be undone; a deletion cannot. | review |

## Open decisions

| Topic | Options | Status |
|---|---|---|
| Calculated tables in models (for example a date table built in DAX) | Treat like LAY-04, or allow a short list | open |
| Uniqueness check per grain (KEY-03) | Keep as review, or add a linter check that reads the DQ register by grain | open |
