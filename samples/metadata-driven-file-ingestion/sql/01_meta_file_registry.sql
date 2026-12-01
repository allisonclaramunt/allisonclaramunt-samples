-- =============================================================================
-- meta.file_registry
-- One row per business file the framework can load.
-- A new file is a new row here (plus its load-group link), never new code.
-- =============================================================================

-- Step 1: the schema for all framework metadata.
IF SCHEMA_ID(N'meta') IS NULL
    EXEC (N'CREATE SCHEMA meta');
GO

-- Step 2: the registry table.
IF OBJECT_ID(N'meta.file_registry', N'U') IS NULL
BEGIN
    CREATE TABLE meta.file_registry
    (
        file_id            INT            NOT NULL,  -- explicit ID, no identity: the same ID in every environment
        file_key           NVARCHAR(100)  NOT NULL,  -- short readable name, e.g. budget
        folder_path        NVARCHAR(400)  NOT NULL,  -- folder under the files root, e.g. planning/budget
        file_name_pattern  NVARCHAR(400)  NOT NULL,  -- regex on the file name, e.g. ^FY\d{4}_Budget\.xlsx$
        sheet_name         NVARCHAR(100)  NOT NULL,  -- worksheet to read
        header_row         INT            NOT NULL
            CONSTRAINT df_file_registry_header_row DEFAULT (1),  -- 1 = first row holds the column names
        target_table       NVARCHAR(200)  NOT NULL,  -- Bronze Delta table in lh_bronze
        load_mode          VARCHAR(10)    NOT NULL,  -- REPLACE: replace this file's rows; FULL: overwrite the table
        source_tag_rule    NVARCHAR(400)  NULL,      -- regex on the file name; its capture groups form the source tag
                                                     -- NULL = the file name without extension
        is_active          BIT            NOT NULL
            CONSTRAINT df_file_registry_is_active DEFAULT (1),
        description        NVARCHAR(400)  NULL,
        CONSTRAINT pk_file_registry PRIMARY KEY (file_id),
        CONSTRAINT uq_file_registry_file_key UNIQUE (file_key),
        CONSTRAINT ck_file_registry_load_mode CHECK (load_mode IN ('REPLACE', 'FULL')),
        CONSTRAINT ck_file_registry_header_row CHECK (header_row >= 1)
    );
END;
GO
