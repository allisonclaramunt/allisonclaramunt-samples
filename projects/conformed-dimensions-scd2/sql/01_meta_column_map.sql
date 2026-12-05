-- meta.column_map: the columns of each Silver table, and which of them form the SAP primary key.
-- The dimension library reads is_key = 'X', drops the client (MANDT) and the language (SPRAS),
-- and takes the one field left as the member's code.
-- Seed rows: the customer dimension (KNA1) and the country dimension it links to (T005, T005T).
-- Keep data/meta_column_map.csv in step with the seed rows; a test compares them.

IF SCHEMA_ID(N'meta') IS NULL
    EXEC (N'CREATE SCHEMA meta');
GO

IF OBJECT_ID(N'meta.column_map', N'U') IS NULL
BEGIN
    CREATE TABLE meta.column_map
    (
        column_map_id  INT IDENTITY(1, 1) NOT NULL,
        table_name     NVARCHAR(30)  NOT NULL,   -- SAP table, for example KNA1
        column_name    NVARCHAR(30)  NOT NULL,   -- SAP field, for example KUNNR
        data_type      NVARCHAR(30)  NOT NULL,
        is_key         CHAR(1)       NOT NULL CONSTRAINT df_column_map_is_key DEFAULT (''),  -- 'X' = primary-key field
        column_order   INT           NOT NULL,
        CONSTRAINT pk_column_map PRIMARY KEY (column_map_id),
        CONSTRAINT uq_column_map_table_column UNIQUE (table_name, column_name),
        CONSTRAINT ck_column_map_is_key CHECK (is_key IN ('', 'X'))
    );
END;
GO

-- Seed rows, added only when the table has none for these SAP tables
IF NOT EXISTS (SELECT 1 FROM meta.column_map WHERE table_name IN (N'KNA1', N'T005', N'T005T'))
BEGIN
    INSERT INTO meta.column_map (table_name, column_name, data_type, is_key, column_order)
    VALUES
        (N'KNA1', N'MANDT', N'nvarchar(3)', 'X', 1),
        (N'KNA1', N'KUNNR', N'nvarchar(10)', 'X', 2),
        (N'KNA1', N'NAME1', N'nvarchar(35)', '', 3),
        (N'KNA1', N'ORT01', N'nvarchar(35)', '', 4),
        (N'KNA1', N'PSTLZ', N'nvarchar(10)', '', 5),
        (N'KNA1', N'LAND1', N'nvarchar(3)', '', 6),
        (N'KNA1', N'SPRAS', N'nvarchar(2)', '', 7),
        (N'KNA1', N'STCEG', N'nvarchar(20)', '', 8),
        (N'KNA1', N'KTOKD', N'nvarchar(4)', '', 9),
        (N'KNA1', N'LOEVM', N'nvarchar(1)', '', 10),
        (N'T005', N'MANDT', N'nvarchar(3)', 'X', 1),
        (N'T005', N'LAND1', N'nvarchar(3)', 'X', 2),
        (N'T005', N'WAERS', N'nvarchar(5)', '', 3),
        (N'T005', N'INTCA', N'nvarchar(2)', '', 4),
        (N'T005T', N'MANDT', N'nvarchar(3)', 'X', 1),
        (N'T005T', N'SPRAS', N'nvarchar(2)', 'X', 2),
        (N'T005T', N'LAND1', N'nvarchar(3)', 'X', 3),
        (N'T005T', N'LANDX', N'nvarchar(15)', '', 4);
END;
GO
