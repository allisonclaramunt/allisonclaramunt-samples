-- meta.usp_build_column_map, BEFORE the fix (kept for the record; do not deploy).
--
-- What it does: adds a column-map row for every source column of every registered table that has none yet.
--
-- The bug: the list of registered tables comes from the batch driver (meta.load_table) only.
-- A table registered only in the intraday driver (meta.load_table_intraday) never gets a map row,
-- so its Silver view is generated with no columns. Nothing fails: the table is just empty of columns.
-- See sp_build_column_map_fixed.sql for the fix.

CREATE OR ALTER PROCEDURE meta.usp_build_column_map
AS
BEGIN
    SET NOCOUNT ON;

    -- Step 1: the registered tables (batch driver only: this is the defect)
    WITH registered_table AS (
        SELECT DISTINCT source_system, source_table
        FROM meta.load_table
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
