-- 01_meta_load_table.sql
-- The driver table of the intraday cycle in sqldb_meta: one row per SAP table and Silver view.
--
-- load_type routes the extraction: INIT = full initial load, INCREMENTAL = change log only.
-- status reports the last load: Running, Loaded, Error or NULL (not started).
-- Only INIT + Running takes a table out of the cycle (the mirror is being reloaded).
-- bronze_version / silver_version_consumed are Delta versions: Silver is refreshed when the first moves past the second.
-- A new table is a new row here, not a code change.

IF SCHEMA_ID('meta') IS NULL
    EXEC('CREATE SCHEMA meta');
GO

CREATE TABLE meta.load_table
(
    load_table_id            INT IDENTITY(1, 1) NOT NULL,
    load_group               VARCHAR(50)    NOT NULL,
    source_system            VARCHAR(10)    NOT NULL,
    sap_table                VARCHAR(30)    NOT NULL,
    key_columns              VARCHAR(200)   NOT NULL,
    silver_view              VARCHAR(100)   NOT NULL,
    load_type                VARCHAR(12)    NOT NULL,
    status                   VARCHAR(10)    NULL,
    status_reason            NVARCHAR(2000) NULL,
    bronze_version           BIGINT         NULL,
    silver_version_consumed  BIGINT         NULL,
    silver_refreshed_at      DATETIME2(0)   NULL,
    updated_at               DATETIME2(0)   NOT NULL CONSTRAINT df_load_table_updated_at DEFAULT SYSUTCDATETIME(),
    CONSTRAINT pk_load_table PRIMARY KEY (load_table_id),
    CONSTRAINT uq_load_table UNIQUE (load_group, source_system, sap_table),
    CONSTRAINT ck_load_table_load_type CHECK (load_type IN ('INIT', 'INCREMENTAL')),
    CONSTRAINT ck_load_table_status CHECK (status IS NULL OR status IN ('Running', 'Loaded', 'Error'))
);
GO

-- Seed rows: the six SAP tables of the production hours load group.
-- CRHD waits for an initial load that has not started (INIT + NULL), so it still takes part in the cycle.
INSERT INTO meta.load_table
    (load_group, source_system, sap_table, key_columns, silver_view, load_type, status)
VALUES
    ('production_hours_intraday', 'SYS_A', 'AFRU', 'MANDT,RUECK,RMZHL', 'sap.afru', 'INCREMENTAL', 'Loaded'),
    ('production_hours_intraday', 'SYS_A', 'AFKO', 'MANDT,AUFNR',       'sap.afko', 'INCREMENTAL', 'Loaded'),
    ('production_hours_intraday', 'SYS_A', 'AFPO', 'MANDT,AUFNR,POSNR', 'sap.afpo', 'INCREMENTAL', 'Loaded'),
    ('production_hours_intraday', 'SYS_A', 'AFVC', 'MANDT,AUFPL,APLZL', 'sap.afvc', 'INCREMENTAL', 'Loaded'),
    ('production_hours_intraday', 'SYS_A', 'AFVV', 'MANDT,AUFPL,APLZL', 'sap.afvv', 'INCREMENTAL', 'Loaded'),
    ('production_hours_intraday', 'SYS_A', 'CRHD', 'MANDT,OBJTY,OBJID', 'sap.crhd', 'INIT',        NULL);
GO

-- The central rename list behind every Silver view: SAP column -> Silver column.
-- Its sample rows are in data/column_map.csv.
CREATE TABLE meta.column_map
(
    sap_table      VARCHAR(30)  NOT NULL,
    column_order   INT          NOT NULL,
    source_column  VARCHAR(30)  NOT NULL,
    silver_column  VARCHAR(100) NOT NULL,
    CONSTRAINT pk_column_map PRIMARY KEY (sap_table, source_column)
);
GO

-- The cycle's first lookup: the tables of a load group that take part in this cycle.
CREATE OR ALTER VIEW meta.v_cycle_tables
AS
SELECT
    load_group,
    sap_table,
    silver_view,
    ISNULL(silver_version_consumed, -1) AS silver_version_consumed
FROM meta.load_table
WHERE NOT (load_type = 'INIT' AND ISNULL(status, '') = 'Running');
GO
