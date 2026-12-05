# Kimball's framework in this portfolio

The designs in this portfolio follow Kimball's framework for dimensional modelling and for the ETL system that feeds it. Each project README has a section "Kimball's framework in this project" that names the technique, where the project applies it and the passage of the book it rests on, with at most one short excerpt per technique.

**The book:** Ralph Kimball and Margy Ross, *The Data Warehouse Toolkit: The Definitive Guide to Dimensional Modeling*, 3rd edition, Wiley, 2013. Page numbers below are those of that edition.

## Dimensional modelling

| Technique | Projects | Chapter, page |
|---|---|---|
| Declaring the grain | [platform-standards-linter](projects/platform-standards-linter/README.md#kimballs-framework-in-this-project) | Ch. 2, p. 39 |
| Unknown and not-applicable rows (the -1 / -2 members) | [conformed-dimensions-scd2](projects/conformed-dimensions-scd2/README.md#kimballs-framework-in-this-project), [platform-standards-linter](projects/platform-standards-linter/README.md#kimballs-framework-in-this-project) | Ch. 2, p. 42 and p. 48 |
| Semi-additive and non-additive facts | [report-performance-tuning](projects/report-performance-tuning/README.md#kimballs-framework-in-this-project) | Ch. 2, p. 42; Ch. 4, p. 114 |
| Conformed facts | [sap-profitability-cost-mapping](projects/sap-profitability-cost-mapping/README.md#kimballs-framework-in-this-project) | Ch. 2, p. 42-43 |
| Transaction fact table | [synapse-to-fabric-migration](projects/synapse-to-fabric-migration/README.md#kimballs-framework-in-this-project), [report-performance-tuning](projects/report-performance-tuning/README.md#kimballs-framework-in-this-project) | Ch. 2, p. 43; Ch. 3, p. 79 |
| Periodic snapshot fact table | [orchestration-dependency-layers](projects/orchestration-dependency-layers/README.md#kimballs-framework-in-this-project), [report-performance-tuning](projects/report-performance-tuning/README.md#kimballs-framework-in-this-project) | Ch. 2, p. 43; Ch. 4, p. 113 |
| Aggregate fact table | [synapse-to-fabric-migration](projects/synapse-to-fabric-migration/README.md#kimballs-framework-in-this-project) | Ch. 2, p. 45 |
| Surrogate keys | [conformed-dimensions-scd2](projects/conformed-dimensions-scd2/README.md#kimballs-framework-in-this-project), [platform-standards-linter](projects/platform-standards-linter/README.md#kimballs-framework-in-this-project) | Ch. 2, p. 46 |
| Natural and durable keys | [conformed-dimensions-scd2](projects/conformed-dimensions-scd2/README.md#kimballs-framework-in-this-project), [platform-standards-linter](projects/platform-standards-linter/README.md#kimballs-framework-in-this-project) | Ch. 2, p. 46-47 |
| Outrigger dimension | [conformed-dimensions-scd2](projects/conformed-dimensions-scd2/README.md#kimballs-framework-in-this-project) | Ch. 2, p. 50 |
| Conformed dimensions | [conformed-dimensions-scd2](projects/conformed-dimensions-scd2/README.md#kimballs-framework-in-this-project) | Ch. 2, p. 51; Ch. 4, p. 130 |
| Drilling across | [conformed-dimensions-scd2](projects/conformed-dimensions-scd2/README.md#kimballs-framework-in-this-project) | Ch. 2, p. 51 |
| Slowly changing dimension type 2 | [conformed-dimensions-scd2](projects/conformed-dimensions-scd2/README.md#kimballs-framework-in-this-project), [data-quality-monitoring](projects/data-quality-monitoring/README.md#kimballs-framework-in-this-project), [platform-standards-linter](projects/platform-standards-linter/README.md#kimballs-framework-in-this-project) | Ch. 2, p. 54 |
| Row effective and expiration dates, current row indicator | [conformed-dimensions-scd2](projects/conformed-dimensions-scd2/README.md#kimballs-framework-in-this-project), [platform-standards-linter](projects/platform-standards-linter/README.md#kimballs-framework-in-this-project) | Ch. 2, p. 54 |
| Timespan tracking for slowly changing balances | [orchestration-dependency-layers](projects/orchestration-dependency-layers/README.md#kimballs-framework-in-this-project) | Ch. 2, p. 62 |
| Dynamic value banding | [report-performance-tuning](projects/report-performance-tuning/README.md#kimballs-framework-in-this-project) | Ch. 2, p. 64; Ch. 10, p. 292 |
| Profit and loss facts | [sap-profitability-cost-mapping](projects/sap-profitability-cost-mapping/README.md#kimballs-framework-in-this-project) | Ch. 6, p. 189; Ch. 15, p. 371 |

## The ETL system

| Technique | Projects | Chapter, page |
|---|---|---|
| Staging the extracted data | [metadata-driven-file-ingestion](projects/metadata-driven-file-ingestion/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 447 |
| Change data capture (subsystem 2) | [near-real-time-sap-cdc](projects/near-real-time-sap-cdc/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 451 |
| Extract system (subsystem 3) | [metadata-driven-file-ingestion](projects/metadata-driven-file-ingestion/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 453 |
| Data quality screens (subsystem 4) | [conformed-dimensions-scd2](projects/conformed-dimensions-scd2/README.md#kimballs-framework-in-this-project), [data-quality-monitoring](projects/data-quality-monitoring/README.md#kimballs-framework-in-this-project), [platform-standards-linter](projects/platform-standards-linter/README.md#kimballs-framework-in-this-project), [cherry-pick-hotfix-promotion](projects/cherry-pick-hotfix-promotion/README.md#kimballs-framework-in-this-project), [sap-profitability-cost-mapping](projects/sap-profitability-cost-mapping/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 457-458 |
| Error event schema (subsystem 5) | [data-quality-monitoring](projects/data-quality-monitoring/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 458 |
| Conforming and survivorship (subsystems 7 and 8) | [conformed-dimensions-scd2](projects/conformed-dimensions-scd2/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 461 |
| Slowly changing dimension manager (subsystem 9) | [conformed-dimensions-scd2](projects/conformed-dimensions-scd2/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 464 |
| Surrogate key generator (subsystem 10) | [synapse-to-fabric-migration](projects/synapse-to-fabric-migration/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 469 |
| Surrogate key pipeline (subsystem 14) | [platform-standards-linter](projects/platform-standards-linter/README.md#kimballs-framework-in-this-project), [synapse-to-fabric-migration](projects/synapse-to-fabric-migration/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 475-476 |
| Metadata-driven job scheduler (subsystem 22) | [orchestration-dependency-layers](projects/orchestration-dependency-layers/README.md#kimballs-framework-in-this-project), [metadata-driven-file-ingestion](projects/metadata-driven-file-ingestion/README.md#kimballs-framework-in-this-project), [near-real-time-sap-cdc](projects/near-real-time-sap-cdc/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 483 |
| Backup system (subsystem 23) | [cicd-azure-devops-fabric](projects/cicd-azure-devops-fabric/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 485 |
| Recovery and restart (subsystem 24) | [orchestration-dependency-layers](projects/orchestration-dependency-layers/README.md#kimballs-framework-in-this-project), [metadata-driven-file-ingestion](projects/metadata-driven-file-ingestion/README.md#kimballs-framework-in-this-project), [sap-profitability-cost-mapping](projects/sap-profitability-cost-mapping/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 487 |
| Version control system (subsystem 25) | [cherry-pick-hotfix-promotion](projects/cherry-pick-hotfix-promotion/README.md#kimballs-framework-in-this-project), [cicd-azure-devops-fabric](projects/cicd-azure-devops-fabric/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 488 |
| Version migration (subsystem 26) | [platform-standards-linter](projects/platform-standards-linter/README.md#kimballs-framework-in-this-project), [synapse-to-fabric-migration](projects/synapse-to-fabric-migration/README.md#kimballs-framework-in-this-project), [cherry-pick-hotfix-promotion](projects/cherry-pick-hotfix-promotion/README.md#kimballs-framework-in-this-project), [cicd-azure-devops-fabric](projects/cicd-azure-devops-fabric/README.md#kimballs-framework-in-this-project), [pbir-front-end-test](projects/pbir-front-end-test/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 488 |
| Workflow monitor (subsystem 27) | [data-quality-monitoring](projects/data-quality-monitoring/README.md#kimballs-framework-in-this-project), [near-real-time-sap-cdc](projects/near-real-time-sap-cdc/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 489 |
| Lineage and dependency analysis (subsystem 29) | [data-quality-monitoring](projects/data-quality-monitoring/README.md#kimballs-framework-in-this-project), [metadata-driven-file-ingestion](projects/metadata-driven-file-ingestion/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 490 |
| Parallelizing (subsystem 31) | [orchestration-dependency-layers](projects/orchestration-dependency-layers/README.md#kimballs-framework-in-this-project), [metadata-driven-file-ingestion](projects/metadata-driven-file-ingestion/README.md#kimballs-framework-in-this-project), [near-real-time-sap-cdc](projects/near-real-time-sap-cdc/README.md#kimballs-framework-in-this-project), [sap-profitability-cost-mapping](projects/sap-profitability-cost-mapping/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 492 |
| Security system (subsystem 32) | [data-quality-monitoring](projects/data-quality-monitoring/README.md#kimballs-framework-in-this-project), [synapse-to-fabric-migration](projects/synapse-to-fabric-migration/README.md#kimballs-framework-in-this-project), [cicd-azure-devops-fabric](projects/cicd-azure-devops-fabric/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 492-493 |
| Metadata repository (subsystem 34) | [platform-standards-linter](projects/platform-standards-linter/README.md#kimballs-framework-in-this-project), [sap-profitability-cost-mapping](projects/sap-profitability-cost-mapping/README.md#kimballs-framework-in-this-project) | Ch. 19, p. 495 |
| Dimensions before facts, dependencies as fixed points of job control | [orchestration-dependency-layers](projects/orchestration-dependency-layers/README.md#kimballs-framework-in-this-project) | Ch. 20, p. 501 |
| Real-time triage: intra-day delivery as micro-batches | [near-real-time-sap-cdc](projects/near-real-time-sap-cdc/README.md#kimballs-framework-in-this-project) | Ch. 20, p. 521-522 |

## The DW/BI lifecycle

| Technique | Projects | Chapter, page |
|---|---|---|
| BI application development: revisit the reports as the model changes | [pbir-front-end-test](projects/pbir-front-end-test/README.md#kimballs-framework-in-this-project) | Ch. 17, p. 423 |
| Testing query response times | [report-performance-tuning](projects/report-performance-tuning/README.md#kimballs-framework-in-this-project) | Ch. 17, p. 423 |
| Testing before deployment, usability included | [pbir-front-end-test](projects/pbir-front-end-test/README.md#kimballs-framework-in-this-project) | Ch. 17, p. 424 |
