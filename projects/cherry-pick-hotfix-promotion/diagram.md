# Hotfix promotion by cherry-pick: the flow

```mermaid
flowchart LR
    dev["dev branch<br/>orchestration change, hotfix, draft"]
    build["1 build_promote_branch.py<br/>branch from qa, cherry-pick -x<br/>of the hotfix only"]
    refused["Refused<br/>a file outside the scope:<br/>nothing created"]
    pre["2 prerelease_check.py<br/>what WOULD be published"]
    review["3 Reviewer<br/>one-commit pull request,<br/>no squash"]
    qa["4 qa branch<br/>merge commit"]
    release["5 deploy_scoped.py<br/>after approval:<br/>ONE workspace folder"]
    run["6 Data run<br/>regular schedule"]
    compare["7 compare_before_after.py<br/>self-test, then before vs after"]

    subgraph fabric["Fabric, QA"]
        process["process workspace<br/>republished"]
        orchestrate["orchestrate workspace<br/>not touched"]
        model["model workspace<br/>not touched"]
    end

    dev -- "hotfix only" --> build
    build -- "outside scope" --> refused
    build --> pre --> review -- "merge" --> qa --> release --> process
    release --> run --> compare
```

The same path serves PROD from the `prod` branch, once QA is confirmed.
