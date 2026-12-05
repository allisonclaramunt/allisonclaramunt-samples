-- Control table: the SAP source systems of the profitability load group.
-- Control tables are rows in a metadata database that tell the pipelines what to do:
-- here, which SAP CO-PA line-item table of which system is transformed, from which Silver table.

CREATE SCHEMA meta;
GO

CREATE TABLE meta.load_table (
    load_group    varchar(50)  NOT NULL,  -- e.g. 'profitability'
    source_system varchar(10)  NOT NULL,  -- SYS_A or SYS_B
    sap_table     varchar(30)  NOT NULL,  -- the CO-PA line-item table of the operating concern
    silver_table  varchar(100) NOT NULL,  -- rename-only Silver table built from meta.column_map
    is_active     bit          NOT NULL DEFAULT 1,
    CONSTRAINT pk_load_table PRIMARY KEY (load_group, source_system, sap_table)
);
GO

INSERT INTO meta.load_table (load_group, source_system, sap_table, silver_table, is_active) VALUES
    ('profitability', 'SYS_A', 'CE1OC01', 'lh_silver.profitability.ce1oc01', 1),
    ('profitability', 'SYS_B', 'CE1OC02', 'lh_silver.profitability.ce1oc02', 1);
GO
