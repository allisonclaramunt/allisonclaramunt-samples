/*
    03_meta_lineage.sql  -  database sqldb_meta

    Table lineage: one row per target table, source table and run, with the source's role.
    Written by the shared read helper in nb_log_lineage, so build notebooks need no lineage code of their own.

    Roles:
      grain        the table that sets the target's grain (one target row per source row or key)
      text         descriptions, for example language-dependent texts
      master_data  attributes from master data
      lookup       small code lists
      fact_source  amounts or quantities that feed a fact
*/

-- Step 1: table
IF OBJECT_ID('meta.table_lineage', 'U') IS NULL
BEGIN
    CREATE TABLE meta.table_lineage
    (
        lineage_id    BIGINT IDENTITY(1, 1) NOT NULL,
        run_id        VARCHAR(64)   NOT NULL,
        target_table  VARCHAR(256)  NOT NULL,   -- lakehouse.table
        source_table  VARCHAR(256)  NOT NULL,   -- lakehouse.table
        source_role   VARCHAR(20)   NOT NULL,
        recorded_at   DATETIME2(0)  NOT NULL,

        CONSTRAINT pk_table_lineage PRIMARY KEY (lineage_id),
        CONSTRAINT uq_table_lineage UNIQUE (run_id, target_table, source_table, source_role),
        CONSTRAINT ck_table_lineage_role CHECK
            (source_role IN ('grain', 'text', 'master_data', 'lookup', 'fact_source')),
        CONSTRAINT ck_table_lineage_not_self CHECK (source_table <> target_table)
    );
END;
GO

-- Step 2: the sources of each target in its latest run
CREATE OR ALTER VIEW meta.v_table_lineage_latest
AS
WITH latest_run AS
(
    SELECT target_table,
           MAX(recorded_at) AS last_recorded_at
    FROM   meta.table_lineage
    GROUP  BY target_table
)
SELECT l.target_table,
       l.source_table,
       l.source_role,
       l.run_id,
       l.recorded_at
FROM   meta.table_lineage AS l
JOIN   latest_run          AS r
       ON  r.target_table     = l.target_table
       AND r.last_recorded_at = l.recorded_at;
GO

-- Step 3: impact question - which targets read a given source? (example)
-- SELECT DISTINCT target_table FROM meta.v_table_lineage_latest WHERE source_table = 'lh_silver.kna1';
