-- Control table: the Silver name of every SAP column. Silver only renames; it never computes.
-- Rule: silver_column = <long name>_<SAP field>. The long name may change when the map is regenerated;
-- the SAP field code at the end never does, so the transformation finds its columns by that code.
-- Seed: the state AFTER the regeneration that renamed the SYS_B value fields (data/column_map_after_rename.csv).
-- Before it, SYS_B VV210 to VV220 were named material_costs_VV210 ... (data/column_map_before_rename.csv).

CREATE TABLE meta.column_map (
    sap_table     varchar(30)  NOT NULL,
    source_column varchar(30)  NOT NULL,  -- SAP field, e.g. VV216
    silver_column varchar(128) NOT NULL,  -- e.g. not_set_VV216
    CONSTRAINT pk_column_map PRIMARY KEY (sap_table, source_column),
    CONSTRAINT ck_column_map_suffix CHECK (silver_column LIKE '%[_]' + source_column)
);
GO

INSERT INTO meta.column_map (sap_table, source_column, silver_column) VALUES
    ('CE1OC01', 'BELNR', 'document_number_BELNR'),
    ('CE1OC01', 'POSNR', 'item_POSNR'),
    ('CE1OC01', 'PERIO', 'period_PERIO'),
    ('CE1OC01', 'BUKRS', 'company_code_BUKRS'),
    ('CE1OC01', 'WERKS', 'plant_WERKS'),
    ('CE1OC01', 'ARTNR', 'material_ARTNR'),
    ('CE1OC01', 'PALEDGER', 'currency_type_PALEDGER'),
    ('CE1OC01', 'VV010', 'ex_factory_sales_VV010'),
    ('CE1OC01', 'VV200', 'raw_material_VV200'),
    ('CE1OC01', 'VV205', 'purchased_parts_VV205'),
    ('CE1OC01', 'VV210', 'components_VV210'),
    ('CE1OC01', 'VV215', 'packaging_VV215'),
    ('CE1OC01', 'VV290', 'material_cost_credit_VV290'),
    ('CE1OC01', 'VV300', 'production_costs_VV300'),
    ('CE1OC01', 'VV310', 'fixed_production_costs_VV310'),
    ('CE1OC02', 'BELNR', 'document_number_BELNR'),
    ('CE1OC02', 'POSNR', 'item_POSNR'),
    ('CE1OC02', 'PERIO', 'period_PERIO'),
    ('CE1OC02', 'BUKRS', 'company_code_BUKRS'),
    ('CE1OC02', 'WERKS', 'plant_WERKS'),
    ('CE1OC02', 'ARTNR', 'material_ARTNR'),
    ('CE1OC02', 'PALEDGER', 'currency_type_PALEDGER'),
    ('CE1OC02', 'VV010', 'ex_factory_sales_VV010'),
    ('CE1OC02', 'VV210', 'raw_material_other_VV210'),
    ('CE1OC02', 'VV211', 'not_set_VV211'),
    ('CE1OC02', 'VV212', 'not_set_VV212'),
    ('CE1OC02', 'VV213', 'not_set_VV213'),
    ('CE1OC02', 'VV214', 'not_set_VV214'),
    ('CE1OC02', 'VV215', 'packaging_material_VV215'),
    ('CE1OC02', 'VV216', 'not_set_VV216'),
    ('CE1OC02', 'VV217', 'not_set_VV217'),
    ('CE1OC02', 'VV218', 'not_set_VV218'),
    ('CE1OC02', 'VV219', 'not_set_VV219'),
    ('CE1OC02', 'VV220', 'material_semi_finished_VV220'),
    ('CE1OC02', 'VV221', 'not_set_VV221'),
    ('CE1OC02', 'VV270', 'not_set_VV270'),
    ('CE1OC02', 'VV300', 'production_costs_VV300'),
    ('CE1OC02', 'VV310', 'fixed_production_costs_VV310');
GO
