/*
    01_meta_dq_check.sql  -  database sqldb_meta

    The data-quality check control table. One row = one check on one table.
    The check runner (nb_run_dq_checks) reads the active rows and runs one helper per check_type.

    Which columns a check type uses:
      not_null        column_name; key_columns = keys shown as samples (optional)
      unique_key      key_columns = the business key; row_filter (optional), for example is_current = '1'
      referential     column_name = fact key; ref_* = the dimension and its key column
      allowed_values  column_name; allowed_values = comma-separated list
      freshness       column_name = the SOURCE extraction timestamp (never the refresh time); max_age_hours
      row_count_min   min_rows
      reconciliation  column_name = Gold amount; ref_* = source table and amount; key_columns = grouping; tolerance_pct

    Every check names its workspace and lakehouse, so it never depends on a notebook's default lakehouse.
    The seed part is additive: it stops when any of its check_ids already exists, and never updates a row.
*/

-- Step 1: schema
IF SCHEMA_ID('meta') IS NULL
    EXEC('CREATE SCHEMA meta');
GO

-- Step 2: table
IF OBJECT_ID('meta.dq_check', 'U') IS NULL
BEGIN
    CREATE TABLE meta.dq_check
    (
        check_id          INT            NOT NULL,
        check_name        NVARCHAR(200)  NOT NULL,
        check_type        VARCHAR(30)    NOT NULL,
        target_workspace  VARCHAR(100)   NOT NULL,
        target_lakehouse  VARCHAR(100)   NOT NULL,
        target_table      VARCHAR(128)   NOT NULL,
        column_name       VARCHAR(128)   NULL,
        key_columns       VARCHAR(400)   NULL,
        row_filter        NVARCHAR(400)  NULL,
        ref_workspace     VARCHAR(100)   NULL,
        ref_lakehouse     VARCHAR(100)   NULL,
        ref_table         VARCHAR(128)   NULL,
        ref_column        VARCHAR(128)   NULL,
        allowed_values    NVARCHAR(400)  NULL,
        max_age_hours     INT            NULL,
        min_rows          INT            NULL,
        tolerance_pct     DECIMAL(9, 4)  NULL,
        severity          VARCHAR(10)    NOT NULL CONSTRAINT df_dq_check_severity DEFAULT ('medium'),
        is_active         BIT            NOT NULL CONSTRAINT df_dq_check_is_active DEFAULT (1),
        created_at        DATETIME2(0)   NOT NULL CONSTRAINT df_dq_check_created_at DEFAULT (SYSUTCDATETIME()),

        CONSTRAINT pk_dq_check PRIMARY KEY (check_id),
        CONSTRAINT ck_dq_check_type CHECK (check_type IN
            ('not_null', 'unique_key', 'referential', 'allowed_values', 'freshness', 'row_count_min', 'reconciliation')),
        CONSTRAINT ck_dq_check_severity CHECK (severity IN ('high', 'medium', 'low')),

        -- Each type must carry the fields its helper needs
        CONSTRAINT ck_dq_check_column CHECK
            (check_type IN ('unique_key', 'row_count_min') OR column_name IS NOT NULL),
        CONSTRAINT ck_dq_check_unique_key CHECK
            (check_type <> 'unique_key' OR key_columns IS NOT NULL),
        CONSTRAINT ck_dq_check_reference CHECK
            (check_type NOT IN ('referential', 'reconciliation')
             OR (ref_workspace IS NOT NULL AND ref_lakehouse IS NOT NULL AND ref_table IS NOT NULL AND ref_column IS NOT NULL)),
        CONSTRAINT ck_dq_check_allowed_values CHECK
            (check_type <> 'allowed_values' OR allowed_values IS NOT NULL),
        CONSTRAINT ck_dq_check_freshness CHECK
            (check_type <> 'freshness' OR max_age_hours > 0),
        CONSTRAINT ck_dq_check_row_count CHECK
            (check_type <> 'row_count_min' OR min_rows >= 0),
        CONSTRAINT ck_dq_check_tolerance CHECK
            (check_type <> 'reconciliation' OR tolerance_pct >= 0)
    );
END;
GO

-- Step 3: seed rows (additive: stop if any of them is already there)
IF EXISTS (SELECT 1 FROM meta.dq_check WHERE check_id BETWEEN 1 AND 11)
    THROW 50001, 'Checks 1-11 already exist. Nothing was inserted; existing rows are never changed by this script.', 1;
GO

INSERT INTO meta.dq_check
    (check_id, check_name, check_type, target_workspace, target_lakehouse, target_table,
     column_name, key_columns, row_filter, ref_workspace, ref_lakehouse, ref_table, ref_column,
     allowed_values, max_age_hours, min_rows, tolerance_pct, severity, is_active)
VALUES
    -- not_null
    (1,  N'Customer number filled', 'not_null', 'ws_gold', 'lh_gold', 'dim_customer',
         'KUNNR', 'source_system,NAME1', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, 'high', 1),
    (2,  N'Billing document filled', 'not_null', 'ws_gold', 'lh_gold', 'fact_billing',
         'VBELN', 'VBELN,POSNR', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, 'high', 1),
    -- unique_key
    (3,  N'One current row per customer and system', 'unique_key', 'ws_gold', 'lh_gold', 'dim_customer',
         NULL, 'KUNNR,source_system', N'is_current = ''1''', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, 'high', 1),
    (4,  N'One row per billing item', 'unique_key', 'ws_gold', 'lh_gold', 'fact_billing',
         NULL, 'VBELN,POSNR', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, 'high', 1),
    -- referential: the fact key must exist in the dimension
    (5,  N'Billing customer exists in customer dimension', 'referential', 'ws_gold', 'lh_gold', 'fact_billing',
         'KUNNR', NULL, NULL, 'ws_gold', 'lh_gold', 'dim_customer', 'KUNNR', NULL, NULL, NULL, NULL, 'high', 1),
    -- allowed_values
    (6,  N'Billing type is a known type', 'allowed_values', 'ws_gold', 'lh_gold', 'fact_billing',
         'FKART', NULL, NULL, NULL, NULL, NULL, NULL, N'F2,G2,RE', NULL, NULL, NULL, 'medium', 1),
    -- freshness: measured on the source extraction time, not on the Gold load time
    (7,  N'Material data extracted within 26 hours', 'freshness', 'ws_gold', 'lh_gold', 'dim_material',
         'source_extracted_at', NULL, NULL, NULL, NULL, NULL, NULL, NULL, 26, NULL, NULL, 'high', 1),
    (8,  N'Billing data extracted within 26 hours', 'freshness', 'ws_gold', 'lh_gold', 'fact_billing',
         'source_extracted_at', NULL, NULL, NULL, NULL, NULL, NULL, NULL, 26, NULL, NULL, 'high', 1),
    -- row_count_min
    (9,  N'Billing has at least 10 rows', 'row_count_min', 'ws_gold', 'lh_gold', 'fact_billing',
         NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, 10, NULL, 'medium', 1),
    (10, N'Returns has at least 1 row', 'row_count_min', 'ws_gold', 'lh_gold', 'fact_returns',
         NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, 1, NULL, 'medium', 1),
    -- reconciliation: Gold total vs source total per company, within 0.5 %
    (11, N'Billing net value matches source per company', 'reconciliation', 'ws_gold', 'lh_gold', 'fact_billing',
         'NETWR', 'BUKRS', NULL, 'ws_data', 'lh_bronze', 'billing_totals', 'NETWR_total', NULL, NULL, NULL, 0.5, 'high', 1);
GO
