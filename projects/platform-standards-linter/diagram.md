# Platform standards: rules, checks and fixes

```mermaid
flowchart TB
    rules["standards/architecture_rules.md<br/>28 rules in 8 areas<br/>changed here first"]

    subgraph automated["Rules marked automated (6)"]
        export["Workspace export<br/>fabric/ items in git format<br/>config/ CSV of the control tables"]
        linter["tools/lint_platform.py<br/>runs in CI on every change"]
        lintout["Findings<br/>rule ID, file, line"]
        export --> linter --> lintout
    end

    subgraph human["Rules marked review (22)"]
        checklist["reviews/review_checklist.md<br/>writers, concurrency, grain,<br/>parity, failures, readability"]
        review["Review of the build<br/>evidence, impact, fix asked,<br/>decision"]
        checklist --> review
    end

    rules --> linter
    rules --> checklist

    lintout --> gate{"Any blocker?"}
    review --> gate
    gate -- "yes" --> fixbuild["Fix in the product build<br/>then check again"]
    gate -- "no" --> release["Release to test,<br/>then production"]
    fixbuild --> linter

    review -- "defect in shared code" --> cause["Root cause<br/>e.g. column map skipped<br/>intraday-only tables"]
    cause --> fix["Shared-code fix, additive only<br/>sql/sp_build_column_map_fixed.sql<br/>dry run, then roll back"]
    fix -- "new or sharper rule<br/>(CFG-04, ORC-01)" --> rules
```

- **One source of truth.** Both paths start from the same rules file; a rule says whether the linter or a person checks it.
- **The linter sees one workspace.** A second writer in another workspace (the calendar case) is found by review, which is why ORC-01 is a review rule.
- **Fixes feed the rules.** A defect found in shared code becomes an additive fix and a new or sharper rule.
