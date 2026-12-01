-- =====================================================================
-- 02_meta_source_owner.sql
-- Metadata database sqldb_meta, schema meta.
--
-- Rule: each SAP source table, per source system, is loaded by exactly
-- one pipeline. Two pipelines writing one table overwrite each other's
-- results (for example a reload without history over a historized table).
--
-- The table records the owner. The check query lists tables that have
-- more than one active owner; it must return no rows before a first run
-- in a new environment.
-- =====================================================================

-- Step 1: one row per (pipeline, source system, source table) mapping
CREATE TABLE meta.source_table_owner
(
    owner_pipeline varchar(100) NOT NULL,
    source_system  varchar(10)  NOT NULL,   -- SYS_A or SYS_B
    source_table   varchar(30)  NOT NULL,   -- SAP table name, e.g. KNA1
    is_active      char(1)      NOT NULL CONSTRAINT df_source_table_owner_is_active DEFAULT ('X'),
    CONSTRAINT pk_source_table_owner PRIMARY KEY (owner_pipeline, source_system, source_table),
    CONSTRAINT ck_source_table_owner_is_active CHECK (is_active IN ('X', ''))
);
GO

-- Step 2: seed rows (fictitious). Two doubles are left in on purpose:
--   SYS_A.KNA1 is still mapped to an old master-data pipeline;
--   SYS_A.BKPF is mapped to two product pipelines.
-- The switched-off legacy row for SYS_A.LFA1 is not a double.
INSERT INTO meta.source_table_owner (owner_pipeline, source_system, source_table, is_active)
VALUES
    ('pl_load_dimensions',        'SYS_A', 'T005',  'X'),
    ('pl_load_dimensions',        'SYS_A', 'T005S', 'X'),
    ('pl_load_dimensions',        'SYS_A', 'TCURC', 'X'),
    ('pl_load_dimensions',        'SYS_A', 'T023',  'X'),
    ('pl_load_dimensions',        'SYS_A', 'T006',  'X'),
    ('pl_load_dimensions',        'SYS_A', 'T001',  'X'),
    ('pl_load_dimensions',        'SYS_A', 'MARA',  'X'),
    ('pl_load_dimensions',        'SYS_B', 'MARA',  'X'),
    ('pl_load_dimensions',        'SYS_A', 'T001W', 'X'),
    ('pl_load_dimensions',        'SYS_B', 'T001W', 'X'),
    ('pl_load_dimensions',        'SYS_A', 'KNA1',  'X'),
    ('pl_load_dimensions',        'SYS_B', 'KNA1',  'X'),
    ('pl_load_dimensions',        'SYS_A', 'LFA1',  'X'),
    ('pl_load_dimensions',        'SYS_A', 'CRHD',  'X'),
    ('pl_load_dimensions',        'SYS_A', 'AFKO',  'X'),
    ('pl_load_product_sales',     'SYS_A', 'VBAK',  'X'),
    ('pl_load_product_sales',     'SYS_A', 'VBAP',  'X'),
    ('pl_load_product_sales',     'SYS_A', 'BKPF',  'X'),
    ('pl_load_product_finance',   'SYS_A', 'BKPF',  'X'),
    ('pl_load_product_finance',   'SYS_A', 'BSEG',  'X'),
    ('pl_load_legacy_masterdata', 'SYS_A', 'KNA1',  'X'),
    ('pl_load_legacy_masterdata', 'SYS_A', 'LFA1',  '');
GO

-- Step 3: CHECK - source tables with more than one active owner.
-- Expected after clean-up: no rows. With the seed rows: SYS_A.BKPF and SYS_A.KNA1.
-- check:double_owner:start
SELECT
    source_system,
    source_table,
    COUNT(DISTINCT owner_pipeline) AS owner_count
FROM meta.source_table_owner
WHERE is_active = 'X'
GROUP BY source_system, source_table
HAVING COUNT(DISTINCT owner_pipeline) > 1
ORDER BY source_system, source_table
-- check:double_owner:end
;

-- Step 4: the mappings behind each double, so the owners can agree which
-- mapping to switch off. This is the list to clear before the first night
-- in a new environment.
WITH double_owned AS
(
    SELECT source_system, source_table
    FROM meta.source_table_owner
    WHERE is_active = 'X'
    GROUP BY source_system, source_table
    HAVING COUNT(DISTINCT owner_pipeline) > 1
)
SELECT
    o.source_system,
    o.source_table,
    o.owner_pipeline
FROM meta.source_table_owner AS o
JOIN double_owned AS d
    ON d.source_system = o.source_system
   AND d.source_table  = o.source_table
WHERE o.is_active = 'X'
ORDER BY o.source_system, o.source_table, o.owner_pipeline;

-- Step 5: once the check returns no rows, let the database enforce the rule.
-- A filtered unique index allows switched-off rows but only one active owner.
-- (Left as a comment here because the seed rows above contain doubles.)
--
-- UPDATE meta.source_table_owner SET is_active = ''
-- WHERE owner_pipeline = 'pl_load_legacy_masterdata' AND source_system = 'SYS_A' AND source_table = 'KNA1';
--
-- CREATE UNIQUE INDEX ux_source_table_owner_one_active
--     ON meta.source_table_owner (source_system, source_table)
--     WHERE is_active = 'X';
