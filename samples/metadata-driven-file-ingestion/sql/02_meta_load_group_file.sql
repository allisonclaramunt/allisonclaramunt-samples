-- =============================================================================
-- meta.load_group_file
-- Links a registered file to a load group. One pipeline run loads one group.
-- A file can belong to several groups (for example a nightly and a monthly group).
-- =============================================================================

IF OBJECT_ID(N'meta.load_group_file', N'U') IS NULL
BEGIN
    CREATE TABLE meta.load_group_file
    (
        load_group  NVARCHAR(100)  NOT NULL,  -- e.g. planning, sales
        file_id     INT            NOT NULL,  -- meta.file_registry.file_id
        is_active   BIT            NOT NULL
            CONSTRAINT df_load_group_file_is_active DEFAULT (1),
        CONSTRAINT pk_load_group_file PRIMARY KEY (load_group, file_id),
        CONSTRAINT fk_load_group_file_registry
            FOREIGN KEY (file_id) REFERENCES meta.file_registry (file_id)
    );
END;
GO
