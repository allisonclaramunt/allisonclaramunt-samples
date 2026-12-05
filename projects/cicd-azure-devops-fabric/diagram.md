# Release flow

One commit travels from a feature branch to PROD. CI proves it on the pull request; CD builds it once and deploys that same artifact to DEV, QA and, after an approval, PROD. Every stage runs as the release service principal, whose secret lives in Key Vault.

```mermaid
flowchart LR
    feature["feature branch"] --> pr["Pull request into main"]

    subgraph CI["CI: ci-validate.yml (branch policy)"]
        direction TB
        c1["1. item definitions parse"] --> c2["2. naming rules nb_ / pl_ / sm_"]
        c2 --> c3["3. no hard-coded IDs outside parameter.yml"]
        c3 --> c4["4. parameter.yml has DEV, QA, PROD"]
        c4 --> c5["5. unit tests"]
    end

    pr --> CI
    CI -->|"all green, reviewed"| main["main"]
    main --> build["BUILD: one artifact<br/>items + release scripts + DACPAC"]

    subgraph CD["CD: cd-release.yml (same artifact in every stage)"]
        direction LR
        dev["DEV<br/>deploy + checks"] --> qa["QA<br/>deploy + checks"]
        qa --> approval{"Approval on<br/>environment fabric-prod"}
        approval -->|"approved"| prod["PROD<br/>deploy + checks"]
    end

    build --> dev

    subgraph STAGE["Inside each stage (release-stage.yml)"]
        direction TB
        s1["1. back up config rows"] --> s2["2. preview schema (DeployReport)"]
        s2 --> s3["3. publish schema (profile keeps what the stage owns)"]
        s3 --> s4["4. merge config rows (idempotent)"]
        s4 --> s5["5. publish Fabric items (fabric-cicd + parameter.yml: IDs and schedules per stage)"]
        s5 --> s6["6. post-deployment checks"]
    end

    qa -.-> STAGE

    kv[("Key Vault<br/>service principal secret")] --> vg["Variable group per stage<br/>(linked to Key Vault)"]
    vg --> sp["Release service principal"]
    sc["Service connection<br/>&lt;service-connection&gt;"] --> sp
    sp -.->|"runs every stage"| CD

    weekly["weekly-config-export.yml<br/>cron, Monday"] -->|"config rows as CSV"| exportBranch["branch config-export<br/>(config history in git)"]
```
