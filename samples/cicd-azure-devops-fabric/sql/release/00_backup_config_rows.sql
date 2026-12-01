/*
    00_backup_config_rows.sql - runs FIRST in every release, before any config change.

    Copies each config table to meta_backup.<table>_<release_id>, for example
    meta_backup.load_table_rel_20261128_1. A failed release can be compared with, or rolled back to,
    the rows as they were just before it.

    sqlcmd variable: release_id (letters, digits and underscores only), for example rel_20261128_1.
    Safe to run twice: an existing backup of the same release is kept, never overwritten.
*/
SET NOCOUNT ON;
SET XACT_ABORT ON;

DECLARE @release_id SYSNAME = N'$(release_id)';

-- Step 1: the release id becomes part of a table name, so it may hold only letters, digits and underscores
IF LEN(@release_id) = 0 OR @release_id LIKE N'%[^A-Za-z0-9_]%'
    THROW 50001, N'release_id may hold only letters, digits and underscores.', 1;

-- Step 2: the backup schema, owned by dbo
IF SCHEMA_ID(N'meta_backup') IS NULL
    EXEC (N'CREATE SCHEMA meta_backup AUTHORIZATION dbo;');

-- Step 3: the config tables this release may change
DECLARE @config_tables TABLE (table_name SYSNAME NOT NULL);
INSERT INTO @config_tables (table_name)
VALUES (N'load_table'), (N'column_map');

-- Step 4: one copy per config table
DECLARE @table_name SYSNAME;
DECLARE @backup_name SYSNAME;
DECLARE @sql NVARCHAR(MAX);

DECLARE config_table_cursor CURSOR LOCAL FAST_FORWARD FOR
    SELECT table_name FROM @config_tables ORDER BY table_name;

OPEN config_table_cursor;
FETCH NEXT FROM config_table_cursor INTO @table_name;

WHILE @@FETCH_STATUS = 0
BEGIN
    SET @backup_name = @table_name + N'_' + @release_id;

    IF OBJECT_ID(N'meta_backup.' + QUOTENAME(@backup_name), N'U') IS NOT NULL
        -- Re-run of the same release: keep the first backup, it holds the rows before the release
        PRINT N'Kept existing backup meta_backup.' + @backup_name;
    ELSE
    BEGIN
        SET @sql = N'SELECT * INTO meta_backup.' + QUOTENAME(@backup_name)
                 + N' FROM meta.' + QUOTENAME(@table_name) + N';';
        EXEC sys.sp_executesql @sql;
        PRINT N'Backed up meta.' + @table_name + N' to meta_backup.' + @backup_name;
    END;

    FETCH NEXT FROM config_table_cursor INTO @table_name;
END;

CLOSE config_table_cursor;
DEALLOCATE config_table_cursor;
