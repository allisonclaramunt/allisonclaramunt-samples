-- meta.dq_check: data-quality checks registered per Gold table.
-- The platform's DQ engine runs each active check_sql (Spark SQL on the lakehouse) after the load.
-- A check passes when its query returns no rows. severity 'stop' fails the run; 'warn' only reports.
-- The same three rules also run inside the dimension notebook, during the load.
-- Keep each seed row on one line; a test runs these queries against the dimensions built in this project.

IF SCHEMA_ID(N'meta') IS NULL
    EXEC (N'CREATE SCHEMA meta');
GO

IF OBJECT_ID(N'meta.dq_check', N'U') IS NULL
BEGIN
    CREATE TABLE meta.dq_check
    (
        dq_check_id   INT IDENTITY(1, 1) NOT NULL,
        check_name    NVARCHAR(100) NOT NULL,
        target_table  NVARCHAR(200) NOT NULL,   -- lakehouse table, for example lh_gold.dim_customer
        severity      NVARCHAR(10)  NOT NULL,   -- stop | warn
        rule_text     NVARCHAR(400) NOT NULL,   -- the rule in plain words
        check_sql     NVARCHAR(MAX) NOT NULL,   -- returns the failing rows
        is_active     BIT           NOT NULL CONSTRAINT df_dq_check_is_active DEFAULT (1),
        CONSTRAINT pk_dq_check PRIMARY KEY (dq_check_id),
        CONSTRAINT uq_dq_check_name_table UNIQUE (check_name, target_table),
        CONSTRAINT ck_dq_check_severity CHECK (severity IN (N'stop', N'warn'))
    );
END;
GO

-- Seed rows, added only when the customer and country dimensions have no checks yet
IF NOT EXISTS (SELECT 1 FROM meta.dq_check WHERE target_table IN (N'lh_gold.dim_customer', N'lh_gold.dim_country'))
BEGIN
    INSERT INTO meta.dq_check (check_name, target_table, severity, rule_text, check_sql)
    VALUES
        (N'one_current_version', N'lh_gold.dim_customer', N'stop', N'Every member has exactly one current version', N'SELECT member_key FROM lh_gold.dim_customer GROUP BY member_key HAVING SUM(CASE WHEN is_current THEN 1 ELSE 0 END) <> 1'),
        (N'no_gaps_or_overlaps', N'lh_gold.dim_customer', N'stop', N'Each version starts the day after the previous one ends', N'SELECT member_key, valid_from FROM (SELECT member_key, valid_from, valid_to, LAG(valid_to) OVER (PARTITION BY member_key ORDER BY valid_from, valid_to) AS previous_end FROM lh_gold.dim_customer) AS v WHERE (previous_end IS NOT NULL AND DATE_SUB(valid_from, 1) <> previous_end) OR valid_to < valid_from'),
        (N'unique_version_key', N'lh_gold.dim_customer', N'stop', N'No two rows share a version key', N'SELECT version_key FROM lh_gold.dim_customer GROUP BY version_key HAVING COUNT(*) > 1'),
        (N'one_current_version', N'lh_gold.dim_country', N'stop', N'Every member has exactly one current version', N'SELECT member_key FROM lh_gold.dim_country GROUP BY member_key HAVING SUM(CASE WHEN is_current THEN 1 ELSE 0 END) <> 1'),
        (N'no_gaps_or_overlaps', N'lh_gold.dim_country', N'stop', N'Each version starts the day after the previous one ends', N'SELECT member_key, valid_from FROM (SELECT member_key, valid_from, valid_to, LAG(valid_to) OVER (PARTITION BY member_key ORDER BY valid_from, valid_to) AS previous_end FROM lh_gold.dim_country) AS v WHERE (previous_end IS NOT NULL AND DATE_SUB(valid_from, 1) <> previous_end) OR valid_to < valid_from'),
        (N'unique_version_key', N'lh_gold.dim_country', N'stop', N'No two rows share a version key', N'SELECT version_key FROM lh_gold.dim_country GROUP BY version_key HAVING COUNT(*) > 1');
END;
GO
