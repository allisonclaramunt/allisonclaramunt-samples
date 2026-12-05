-- Source workload: fictitious dedicated SQL pool sqldw_sales (Azure Synapse) of the synapse-to-fabric-migration project.
-- The customer master (KNA1) is read straight from the raw Parquet copies through an external table.

CREATE SCHEMA ext;
GO

CREATE SCHEMA stg;
GO

CREATE EXTERNAL DATA SOURCE eds_raw
WITH (
    LOCATION = 'abfss://raw@stcontosolake.dfs.core.windows.net',
    TYPE = HADOOP
);
GO

CREATE EXTERNAL FILE FORMAT eff_parquet
WITH (
    FORMAT_TYPE = PARQUET,
    DATA_COMPRESSION = 'org.apache.hadoop.io.compress.SnappyCodec'
);
GO

CREATE EXTERNAL TABLE ext.kna1
(
    KUNNR NVARCHAR(10) NOT NULL,
    NAME1 NVARCHAR(35) NULL,
    LAND1 NVARCHAR(3) NULL
)
WITH (
    LOCATION = '/erp/KNA1/',
    DATA_SOURCE = eds_raw,
    FILE_FORMAT = eff_parquet
);
GO
