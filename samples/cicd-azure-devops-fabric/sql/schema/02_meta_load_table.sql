-- One row per source table to load.
-- release_scope: 'RELEASE' rows travel to QA and PROD; 'DEV' rows (the default) stay in DEV.
-- last_load_utc: each stage keeps its own load state; a release never copies it.
CREATE TABLE [meta].[load_table]
(
    [load_table_id]  INT IDENTITY (1, 1) NOT NULL,
    [load_group]     NVARCHAR (50)       NOT NULL,
    [source_system]  NVARCHAR (10)       NOT NULL,
    [source_table]   NVARCHAR (128)      NOT NULL,
    [target_table]   NVARCHAR (128)      NOT NULL,
    [is_active]      BIT                 NOT NULL CONSTRAINT [df_load_table_is_active] DEFAULT (1),
    [release_scope]  NVARCHAR (10)       NOT NULL CONSTRAINT [df_load_table_release_scope] DEFAULT (N'DEV'),
    [last_load_utc]  DATETIME2 (0)       NULL,
    CONSTRAINT [pk_load_table] PRIMARY KEY CLUSTERED ([load_table_id]),
    CONSTRAINT [uq_load_table_source] UNIQUE ([source_system], [source_table]),
    CONSTRAINT [ck_load_table_release_scope] CHECK ([release_scope] IN (N'DEV', N'RELEASE'))
);
GO
