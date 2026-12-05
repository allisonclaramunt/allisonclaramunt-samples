/*
    20_post_release_checks.sql - read-only checks after the config release. Changes nothing.

    sqlcmd variable: stage (DEV, QA or PROD).
    Fails the release step (THROW) when a check finds rows; the findings are listed first.

    Checks:
    1. the config tables are not empty;
    2. outside DEV, no config text still points at DEV (a DEV host name or a DEV ID);
    3. no broken accents: UTF-8 text read as ANSI shows up as "Ã" followed by a second character.
*/
SET NOCOUNT ON;

DECLARE @stage NVARCHAR(10) = N'$(stage)';

DECLARE @findings TABLE (check_name NVARCHAR(50) NOT NULL, config_table SYSNAME NOT NULL, detail NVARCHAR(400) NOT NULL);

-- Step 1: config tables must hold rows
IF NOT EXISTS (SELECT 1 FROM meta.load_table)
    INSERT INTO @findings VALUES (N'empty table', N'meta.load_table', N'no rows');
IF NOT EXISTS (SELECT 1 FROM meta.column_map)
    INSERT INTO @findings VALUES (N'empty table', N'meta.column_map', N'no rows');

-- Step 2: DEV values left in QA or PROD (LIKE fragments; [_] is a literal underscore)
DECLARE @dev_markers TABLE (marker NVARCHAR(100) NOT NULL);
INSERT INTO @dev_markers VALUES (N'-dev.'), (N'[_]dev[_]'), (N'00000000a');

IF @stage <> N'DEV'
BEGIN
    INSERT INTO @findings (check_name, config_table, detail)
    SELECT N'DEV value', N'meta.load_table', CONCAT(t.source_system, N'.', t.source_table, N' -> ', t.target_table)
    FROM meta.load_table AS t
    JOIN @dev_markers AS m
      ON CONCAT(t.load_group, N'|', t.target_table) LIKE N'%' + m.marker + N'%';

    INSERT INTO @findings (check_name, config_table, detail)
    SELECT N'DEV value', N'meta.column_map', CONCAT(c.source_table, N'.', c.source_column, N' -> ', c.target_column)
    FROM meta.column_map AS c
    JOIN @dev_markers AS m
      ON c.target_column LIKE N'%' + m.marker + N'%';
END;

-- Step 3: broken accents
INSERT INTO @findings (check_name, config_table, detail)
SELECT N'broken accent', N'meta.load_table', CONCAT(t.source_system, N'.', t.source_table, N' -> ', t.target_table)
FROM meta.load_table AS t
WHERE t.target_table LIKE N'%Ã_%';

INSERT INTO @findings (check_name, config_table, detail)
SELECT N'broken accent', N'meta.column_map', CONCAT(c.source_table, N'.', c.source_column, N' -> ', c.target_column)
FROM meta.column_map AS c
WHERE c.target_column LIKE N'%Ã_%';

-- Step 4: report, then fail when anything was found
SELECT check_name, config_table, detail FROM @findings ORDER BY check_name, config_table, detail;

IF EXISTS (SELECT 1 FROM @findings)
    THROW 50002, N'Post-release checks found problems; see the result set above.', 1;

PRINT N'Post-release checks passed for stage ' + @stage + N'.';
