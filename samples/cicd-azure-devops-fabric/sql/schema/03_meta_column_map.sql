-- One row per source column: the name it gets in the target table.
-- release_scope works as in meta.load_table: 'DEV' by default, 'RELEASE' travels.
CREATE TABLE [meta].[column_map]
(
    [source_system]  NVARCHAR (10)   NOT NULL,
    [source_table]   NVARCHAR (128)  NOT NULL,
    [source_column]  NVARCHAR (128)  NOT NULL,
    [target_column]  NVARCHAR (128)  NOT NULL,
    [release_scope]  NVARCHAR (10)   NOT NULL CONSTRAINT [df_column_map_release_scope] DEFAULT (N'DEV'),
    CONSTRAINT [pk_column_map] PRIMARY KEY CLUSTERED ([source_system], [source_table], [source_column]),
    CONSTRAINT [ck_column_map_release_scope] CHECK ([release_scope] IN (N'DEV', N'RELEASE'))
);
GO
