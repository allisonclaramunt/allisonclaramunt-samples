-- 02_meta_run_log.sql
-- The freshness log: append-only, one row per object per cycle (refreshed, skipped or failed).
-- Times are UTC. Rows are never updated: a cycle's story is the set of its rows.

CREATE TABLE meta.run_log
(
    run_log_id     BIGINT IDENTITY(1, 1) NOT NULL,
    cycle_id       VARCHAR(64)    NOT NULL,
    load_group     VARCHAR(50)    NOT NULL,
    object_name    VARCHAR(100)   NOT NULL,
    status         VARCHAR(10)    NOT NULL,
    reason         NVARCHAR(2000) NOT NULL CONSTRAINT df_run_log_reason DEFAULT N'',
    source_marker  VARCHAR(100)   NOT NULL CONSTRAINT df_run_log_source_marker DEFAULT '',
    logged_at      DATETIME2(0)   NOT NULL CONSTRAINT df_run_log_logged_at DEFAULT SYSUTCDATETIME(),
    CONSTRAINT pk_run_log PRIMARY KEY (run_log_id),
    CONSTRAINT ck_run_log_status CHECK (status IN ('refreshed', 'skipped', 'failed'))
);
GO

CREATE INDEX ix_run_log_object ON meta.run_log (object_name, status, logged_at);
CREATE INDEX ix_run_log_cycle ON meta.run_log (cycle_id);
GO

-- Append one log row. Every branch of the cycle calls this; none of them closes the run.
CREATE OR ALTER PROCEDURE meta.usp_log_run
    @cycle_id      VARCHAR(64),
    @load_group    VARCHAR(50),
    @object_name   VARCHAR(100),
    @status        VARCHAR(10),
    @reason        NVARCHAR(2000) = N'',
    @source_marker VARCHAR(100) = ''
AS
BEGIN
    SET NOCOUNT ON;
    INSERT INTO meta.run_log (cycle_id, load_group, object_name, status, reason, source_marker)
    VALUES (@cycle_id, @load_group, @object_name, @status, ISNULL(@reason, N''), ISNULL(@source_marker, ''));
END;
GO

-- After a Silver refresh: store the version consumed, then log the refresh.
CREATE OR ALTER PROCEDURE meta.usp_mark_silver_refreshed
    @cycle_id       VARCHAR(64),
    @load_group     VARCHAR(50),
    @sap_table      VARCHAR(30),
    @bronze_version BIGINT
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @silver_view VARCHAR(100);

    -- Step 1: the driver row remembers what Silver consumed
    UPDATE meta.load_table
    SET bronze_version = @bronze_version,
        silver_version_consumed = @bronze_version,
        silver_refreshed_at = SYSUTCDATETIME(),
        updated_at = SYSUTCDATETIME(),
        @silver_view = silver_view
    WHERE load_group = @load_group
      AND sap_table = @sap_table;

    -- Step 2: one log row for the view
    EXEC meta.usp_log_run
        @cycle_id = @cycle_id,
        @load_group = @load_group,
        @object_name = @silver_view,
        @status = 'refreshed',
        @source_marker = @bronze_version;
END;
GO

-- The Gold gate: did Silver change since the last Gold refresh?
-- source_marker = when any Silver view of the group last changed.
-- last_marker   = the source marker of the last Gold refresh that succeeded.
CREATE OR ALTER VIEW meta.v_gold_gate
AS
WITH silver AS
(
    SELECT load_group, CONVERT(VARCHAR(19), MAX(silver_refreshed_at), 120) AS source_marker
    FROM meta.load_table
    GROUP BY load_group
),
gold AS
(
    SELECT load_group, source_marker AS last_marker,
           ROW_NUMBER() OVER (PARTITION BY load_group ORDER BY logged_at DESC, run_log_id DESC) AS row_number_desc
    FROM meta.run_log
    WHERE object_name = 'gold.fact_workcentre_day'
      AND status = 'refreshed'
)
SELECT
    silver.load_group,
    ISNULL(silver.source_marker, '') AS source_marker,
    ISNULL(gold.last_marker, '')     AS last_marker,
    CASE
        WHEN silver.source_marker IS NULL THEN 0
        WHEN gold.last_marker IS NULL THEN 1
        WHEN silver.source_marker > gold.last_marker THEN 1
        ELSE 0
    END AS input_changed
FROM silver
LEFT JOIN gold
    ON gold.load_group = silver.load_group
   AND gold.row_number_desc = 1;
GO
