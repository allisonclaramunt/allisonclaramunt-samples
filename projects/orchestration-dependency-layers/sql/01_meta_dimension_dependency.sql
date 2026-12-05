-- =====================================================================
-- 01_meta_dimension_dependency.sql
-- Metadata database sqldb_meta, schema meta.
--
-- Which base dimensions exist, which notebook builds each one, and which
-- other dimensions each one needs first. A dimension depends on another
-- one when it stores that dimension's surrogate key (dim_customer stores
-- sk_country, so dim_customer depends on dim_country).
--
-- The planner notebook nb_plan_layers reads meta.v_dimension_dependency
-- and turns these rows into layers.
-- =====================================================================

-- Step 1: schema
IF SCHEMA_ID('meta') IS NULL
    EXEC ('CREATE SCHEMA meta');
GO

-- Step 2: one row per dimension
CREATE TABLE meta.dimension
(
    dimension_name varchar(100)     NOT NULL,
    notebook_name  varchar(100)     NOT NULL,
    notebook_id    uniqueidentifier NOT NULL,
    is_active      char(1)          NOT NULL CONSTRAINT df_dimension_is_active DEFAULT ('X'),  -- 'X' = load it, '' = switched off
    description    varchar(200)     NOT NULL,
    CONSTRAINT pk_dimension PRIMARY KEY (dimension_name),
    CONSTRAINT ck_dimension_is_active CHECK (is_active IN ('X', ''))
);
GO

-- Step 3: one row per dependency ("dimension_name needs depends_on first")
-- depends_on has no foreign key on purpose: it must point at an ACTIVE
-- dimension, which a foreign key cannot express. The planner checks it.
CREATE TABLE meta.dimension_dependency
(
    dimension_name varchar(100) NOT NULL,
    depends_on     varchar(100) NOT NULL,
    reason         varchar(200) NOT NULL,
    CONSTRAINT pk_dimension_dependency PRIMARY KEY (dimension_name, depends_on),
    CONSTRAINT fk_dimension_dependency_dimension FOREIGN KEY (dimension_name) REFERENCES meta.dimension (dimension_name),
    CONSTRAINT ck_dimension_dependency_not_self CHECK (dimension_name <> depends_on)
);
GO

-- Step 4: the view the planner reads, one row per dependency.
-- A dimension without dependencies appears once, with a blank depends_on.
CREATE OR ALTER VIEW meta.v_dimension_dependency
AS
SELECT
    d.dimension_name,
    d.notebook_name,
    CONVERT(varchar(36), d.notebook_id) AS notebook_id,
    ISNULL(dd.depends_on, '')           AS depends_on,
    d.is_active
FROM meta.dimension AS d
LEFT JOIN meta.dimension_dependency AS dd
    ON dd.dimension_name = d.dimension_name;
GO

-- Step 5: seed rows (fictitious). 12 active dimensions, 1 switched off.
INSERT INTO meta.dimension (dimension_name, notebook_name, notebook_id, is_active, description)
VALUES
    ('dim_country',               'nb_build_dim_country',               '00000000-0000-0000-0000-000000004101', 'X', 'Countries (T005)'),
    ('dim_currency',              'nb_build_dim_currency',              '00000000-0000-0000-0000-000000004102', 'X', 'Currencies (TCURC)'),
    ('dim_material_group',        'nb_build_dim_material_group',        '00000000-0000-0000-0000-000000004103', 'X', 'Material groups (T023)'),
    ('dim_unit_of_measure',       'nb_build_dim_unit_of_measure',       '00000000-0000-0000-0000-000000004104', 'X', 'Units of measure (T006)'),
    ('dim_region',                'nb_build_dim_region',                '00000000-0000-0000-0000-000000004105', 'X', 'Regions within a country (T005S)'),
    ('dim_company_code',          'nb_build_dim_company_code',          '00000000-0000-0000-0000-000000004106', 'X', 'Company codes (T001)'),
    ('dim_material',              'nb_build_dim_material',              '00000000-0000-0000-0000-000000004107', 'X', 'Materials (MARA)'),
    ('dim_plant',                 'nb_build_dim_plant',                 '00000000-0000-0000-0000-000000004108', 'X', 'Plants (T001W)'),
    ('dim_customer',              'nb_build_dim_customer',              '00000000-0000-0000-0000-000000004109', 'X', 'Customers (KNA1)'),
    ('dim_supplier',              'nb_build_dim_supplier',              '00000000-0000-0000-0000-000000004110', 'X', 'Suppliers (LFA1)'),
    ('dim_work_center',           'nb_build_dim_work_center',           '00000000-0000-0000-0000-000000004111', 'X', 'Work centers (CRHD)'),
    ('dim_production_order',      'nb_build_dim_production_order',      '00000000-0000-0000-0000-000000004112', 'X', 'Production orders (AFKO)'),
    ('dim_customer_group_legacy', 'nb_build_dim_customer_group_legacy', '00000000-0000-0000-0000-000000004113', '',  'Old customer groups, switched off');
GO

INSERT INTO meta.dimension_dependency (dimension_name, depends_on, reason)
VALUES
    ('dim_region',           'dim_country',         'stores sk_country'),
    ('dim_company_code',     'dim_country',         'stores sk_country'),
    ('dim_company_code',     'dim_currency',        'stores sk_currency'),
    ('dim_material',         'dim_material_group',  'stores sk_material_group'),
    ('dim_material',         'dim_unit_of_measure', 'stores sk_unit_of_measure'),
    ('dim_plant',            'dim_country',         'stores sk_country'),
    ('dim_customer',         'dim_country',         'stores sk_country'),
    ('dim_customer',         'dim_region',          'stores sk_region'),
    ('dim_supplier',         'dim_country',         'stores sk_country'),
    ('dim_supplier',         'dim_region',          'stores sk_region'),
    ('dim_work_center',      'dim_plant',           'stores sk_plant'),
    ('dim_production_order', 'dim_material',        'stores sk_material'),
    ('dim_production_order', 'dim_plant',           'stores sk_plant'),
    ('dim_production_order', 'dim_work_center',     'stores sk_work_center');
GO

-- Step 6: check query. Dependencies of active dimensions that point at no
-- active dimension. The planner stops on the same condition; this query
-- lets a person see it before a run. Expected: no rows.
SELECT
    dd.dimension_name,
    dd.depends_on
FROM meta.dimension_dependency AS dd
JOIN meta.dimension AS d
    ON d.dimension_name = dd.dimension_name
   AND d.is_active = 'X'
LEFT JOIN meta.dimension AS target
    ON target.dimension_name = dd.depends_on
   AND target.is_active = 'X'
WHERE target.dimension_name IS NULL
ORDER BY dd.dimension_name, dd.depends_on;

-- Expected layers for the seed rows (built by nb_plan_layers):
--   layer 1: dim_country, dim_currency, dim_material_group, dim_unit_of_measure
--   layer 2: dim_company_code, dim_material, dim_plant, dim_region
--   layer 3: dim_customer, dim_supplier, dim_work_center
--   layer 4: dim_production_order
