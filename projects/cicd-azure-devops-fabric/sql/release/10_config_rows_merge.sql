/*
    10_config_rows_merge.sql - the config rows that travel with this release (release_scope = 'RELEASE').

    Idempotent, safe to run twice:
    - a row is matched on its business key, never on an identity value that differs per stage;
    - a matched row is updated only when a value differs, so the second run changes 0 rows;
    - a missing row is inserted.

    What it never does:
    - delete: rows that exist only in the target stage stay (no WHEN NOT MATCHED BY SOURCE);
    - touch last_load_utc: each stage keeps its own load state, so a release never triggers full reloads.

    Rollback: the rows before the release are in meta_backup.<table>_<release_id> (00_backup_config_rows.sql).
*/
SET NOCOUNT ON;
SET XACT_ABORT ON;

BEGIN TRANSACTION;

-- Step 1: load tables of this release
DECLARE @load_table TABLE
(
    load_group     NVARCHAR(50)  NOT NULL,
    source_system  NVARCHAR(10)  NOT NULL,
    source_table   NVARCHAR(128) NOT NULL,
    target_table   NVARCHAR(128) NOT NULL,
    is_active      BIT           NOT NULL
);

INSERT INTO @load_table (load_group, source_system, source_table, target_table, is_active)
VALUES
    (N'daily', N'SYS_A', N'KNA1', N'customer', 1),
    (N'daily', N'SYS_B', N'KNA1', N'customer', 1),
    (N'daily', N'SYS_A', N'MARA', N'material', 1);

-- Step 2: merge them on the business key (source_system, source_table)
MERGE meta.load_table AS target
USING @load_table AS source
    ON  target.source_system = source.source_system
    AND target.source_table  = source.source_table
WHEN MATCHED AND (
        target.load_group    <> source.load_group
     OR target.target_table  <> source.target_table
     OR target.is_active     <> source.is_active
     OR target.release_scope <> N'RELEASE'
    )
    THEN UPDATE SET
        target.load_group    = source.load_group,
        target.target_table  = source.target_table,
        target.is_active     = source.is_active,
        target.release_scope = N'RELEASE'
WHEN NOT MATCHED BY TARGET
    THEN INSERT (load_group, source_system, source_table, target_table, is_active, release_scope)
         VALUES (source.load_group, source.source_system, source.source_table, source.target_table, source.is_active, N'RELEASE')
OUTPUT $action AS merge_action, N'meta.load_table' AS config_table, inserted.source_system, inserted.source_table;

-- Step 3: column mappings of this release
DECLARE @column_map TABLE
(
    source_system  NVARCHAR(10)  NOT NULL,
    source_table   NVARCHAR(128) NOT NULL,
    source_column  NVARCHAR(128) NOT NULL,
    target_column  NVARCHAR(128) NOT NULL
);

INSERT INTO @column_map (source_system, source_table, source_column, target_column)
VALUES
    (N'SYS_A', N'KNA1', N'KUNNR', N'customer_code'),
    (N'SYS_A', N'KNA1', N'LAND1', N'country_code'),
    (N'SYS_B', N'KNA1', N'KUNNR', N'customer_code'),
    (N'SYS_B', N'KNA1', N'LAND1', N'country_code'),
    (N'SYS_A', N'MARA', N'MATNR', N'material_code');

-- Step 4: merge them on the business key (source_system, source_table, source_column)
MERGE meta.column_map AS target
USING @column_map AS source
    ON  target.source_system = source.source_system
    AND target.source_table  = source.source_table
    AND target.source_column = source.source_column
WHEN MATCHED AND (
        target.target_column <> source.target_column
     OR target.release_scope <> N'RELEASE'
    )
    THEN UPDATE SET
        target.target_column = source.target_column,
        target.release_scope = N'RELEASE'
WHEN NOT MATCHED BY TARGET
    THEN INSERT (source_system, source_table, source_column, target_column, release_scope)
         VALUES (source.source_system, source.source_table, source.source_column, source.target_column, N'RELEASE')
OUTPUT $action AS merge_action, N'meta.column_map' AS config_table, inserted.source_system, inserted.source_table;

COMMIT TRANSACTION;
