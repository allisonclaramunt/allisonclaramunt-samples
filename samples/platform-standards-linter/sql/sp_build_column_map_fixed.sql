-- meta.usp_build_column_map, AFTER the fix.
--
-- What it does: adds a column-map row for every source column of every registered table that has none yet.
--
-- The bug it fixes: the old version read its table list from the batch driver (meta.load_table) only,
-- so a table registered only for intraday loads (meta.load_table_intraday) got no map rows and an
-- empty Silver view. The table list is now the union of both driver tables.
--
-- Additive only (rule CFG-01): the procedure inserts missing rows. It never updates or deletes a map row,
-- so every table already mapped keeps exactly the Silver names it had. Running it twice adds nothing.
--
-- Note: the intraday path does not call this procedure. A new intraday-only table needs one run of it
-- after its registration.

CREATE OR ALTER PROCEDURE meta.usp_build_column_map
AS
BEGIN
    SET NOCOUNT ON;

    -- Step 0: stop when this is not the metadata database
    IF DB_NAME() NOT LIKE 'sqldb_meta%'
        THROW 50001, 'meta.usp_build_column_map runs only on the metadata database.', 1;

    -- Step 1: the registered tables, from EVERY driver table that can register one
    WITH registered_table AS (
        SELECT source_system, source_table
        FROM meta.load_table
        UNION   -- UNION, not UNION ALL: a table in both drivers is mapped once
        SELECT source_system, source_table
        FROM meta.load_table_intraday
    )

    -- Step 2: add the columns that have no map row yet (existing rows are never touched)
    INSERT INTO meta.column_map (source_system, source_table, source_column, destination_column, column_position)
    SELECT
        c.source_system,
        c.source_table,
        c.column_name,
        CASE
            WHEN TRIM(c.column_text) <> '' THEN LOWER(REPLACE(TRIM(c.column_text), ' ', '_'))
            ELSE LOWER(c.column_name)
        END AS destination_column,
        c.column_position
    FROM registered_table AS t
    JOIN meta.source_column AS c
        ON  c.source_system = t.source_system
        AND c.source_table  = t.source_table
    WHERE NOT EXISTS (
        SELECT 1
        FROM meta.column_map AS m
        WHERE m.source_system = c.source_system
          AND m.source_table  = c.source_table
          AND m.source_column = c.column_name
    );

    -- Step 3: report how many rows were added
    SELECT @@ROWCOUNT AS rows_added;
END;
GO

-- Dry run before releasing: run inside a transaction, check, then roll back.
-- Expected: rows only for the intraday-only tables; no other table changes; no transaction left open.
--
-- BEGIN TRANSACTION;
--     EXEC meta.usp_build_column_map;
--     SELECT source_system, source_table, COUNT(*) AS new_rows
--     FROM meta.column_map
--     WHERE created_at >= DATEADD(MINUTE, -5, SYSUTCDATETIME())
--     GROUP BY source_system, source_table;
-- ROLLBACK TRANSACTION;
-- SELECT @@TRANCOUNT AS open_transactions;   -- expected 0
