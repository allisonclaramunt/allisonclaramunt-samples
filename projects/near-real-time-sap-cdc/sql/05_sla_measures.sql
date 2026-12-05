-- 05_sla_measures.sql
-- Measuring the 20-minute SLA from the log tables of the metadata database.
--
-- Three numbers get called "the SLA". They answer different questions:
--   1. Pipeline latency = THE SLA. data_as_of -> available in Gold, counted only on cycles where the data moved.
--   2. Data age: the same subtraction on every cycle. It grows on a quiet night by design: nothing was posted.
--   3. Delivery cadence: how often a Gold refresh lands (meta.v_freshness_summary in 03_freshness_views.sql).
--      It is a rhythm, not a latency: a quiet night shows as one long window.
-- Failed cycles are reported on their own, from meta.cycle_run: a cycle that stops before Gold writes no Gold row,
-- so the Gold rows alone can never show it.
--
-- Every view here reads a few hundred small log rows with T-SQL. No Spark session starts and the Gold data is
-- never read, so measuring costs almost no capacity.
-- Times are UTC.

-- ---------------------------------------------------------------- what the cycle writes

-- Two columns on the Gold rows of meta.run_log (they stay NULL on Silver rows).
--   data_as_of    = the start of the cycle that brought the newest data into Gold.
--                   When a refresh leaves the content unchanged, the previous value is carried over.
--   content_value = a checksum of the Gold fact (total hours), to tell whether a refresh changed what the report shows.
ALTER TABLE meta.run_log ADD
    data_as_of    DATETIME2(0)   NULL,
    content_value DECIMAL(19, 4) NULL;
GO

-- One row per run of pl_cycle_intraday: opened at the start, closed at the end.
-- A run that stops before its last step keeps status 'running' with no ended_at.
CREATE TABLE meta.cycle_run
(
    cycle_id    VARCHAR(64)    NOT NULL,
    load_group  VARCHAR(50)    NOT NULL,
    started_at  DATETIME2(0)   NOT NULL CONSTRAINT df_cycle_run_started_at DEFAULT SYSUTCDATETIME(),
    ended_at    DATETIME2(0)   NULL,
    status      VARCHAR(10)    NOT NULL CONSTRAINT df_cycle_run_status DEFAULT 'running',
    message     NVARCHAR(2000) NOT NULL CONSTRAINT df_cycle_run_message DEFAULT N'',
    CONSTRAINT pk_cycle_run PRIMARY KEY (cycle_id),
    CONSTRAINT ck_cycle_run_status CHECK (status IN ('running', 'succeeded', 'failed'))
);
GO

CREATE INDEX ix_cycle_run_started ON meta.cycle_run (load_group, started_at);
GO

-- First step of the cycle.
CREATE OR ALTER PROCEDURE meta.usp_cycle_started
    @cycle_id   VARCHAR(64),
    @load_group VARCHAR(50)
AS
BEGIN
    SET NOCOUNT ON;
    INSERT INTO meta.cycle_run (cycle_id, load_group) VALUES (@cycle_id, @load_group);
END;
GO

-- Last step of the cycle: 'succeeded' or 'failed', with the health message.
CREATE OR ALTER PROCEDURE meta.usp_cycle_ended
    @cycle_id VARCHAR(64),
    @status   VARCHAR(10),
    @message  NVARCHAR(2000) = N''
AS
BEGIN
    SET NOCOUNT ON;
    UPDATE meta.cycle_run
    SET ended_at = SYSUTCDATETIME(),
        status = @status,
        message = ISNULL(@message, N'')
    WHERE cycle_id = @cycle_id;
END;
GO

-- The Gold log row, stamped with data_as_of and content_value in the same insert (the log stays append-only).
-- Rule: new content -> data_as_of = this cycle's start; same content or no refresh -> carry the previous values over.
CREATE OR ALTER PROCEDURE meta.usp_log_gold_run
    @cycle_id      VARCHAR(64),
    @load_group    VARCHAR(50),
    @object_name   VARCHAR(100),
    @status        VARCHAR(10),
    @reason        NVARCHAR(2000) = N'',
    @source_marker VARCHAR(100) = '',
    @content_value VARCHAR(40) = ''
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @new_value DECIMAL(19, 4) = TRY_CONVERT(DECIMAL(19, 4), NULLIF(@content_value, ''));
    DECLARE @started_at DATETIME2(0) = (SELECT started_at FROM meta.cycle_run WHERE cycle_id = @cycle_id);
    DECLARE @previous_as_of DATETIME2(0), @previous_value DECIMAL(19, 4);
    DECLARE @data_as_of DATETIME2(0), @stamp_value DECIMAL(19, 4);

    -- Step 1: the previous stamped Gold row of the group
    SELECT TOP (1) @previous_as_of = data_as_of, @previous_value = content_value
    FROM meta.run_log
    WHERE load_group = @load_group
      AND object_name = @object_name
      AND data_as_of IS NOT NULL
    ORDER BY logged_at DESC, run_log_id DESC;

    -- Step 2: the stamp
    IF @status = 'refreshed' AND @new_value IS NOT NULL AND (@previous_value IS NULL OR @new_value <> @previous_value)
        SELECT @data_as_of = @started_at, @stamp_value = @new_value;       -- new content: the data is as of this cycle
    ELSE IF @status = 'refreshed' AND @new_value IS NOT NULL
        SELECT @data_as_of = @previous_as_of, @stamp_value = @new_value;   -- refreshed, same content: nothing new
    ELSE
        SELECT @data_as_of = @previous_as_of, @stamp_value = @previous_value;  -- skipped or failed: carried over

    -- Step 3: one log row, stamp included
    INSERT INTO meta.run_log (cycle_id, load_group, object_name, status, reason, source_marker, data_as_of, content_value)
    VALUES (@cycle_id, @load_group, @object_name, @status, ISNULL(@reason, N''), ISNULL(@source_marker, ''),
            @data_as_of, @stamp_value);
END;
GO

-- ---------------------------------------------------------------- the three measures

-- Every stamped Gold row with its predecessor: the base of measures 1 and 2.
CREATE OR ALTER VIEW meta.v_sla_gold_cycles
AS
WITH gold AS
(
    SELECT
        load_group,
        cycle_id,
        status,
        logged_at AS available_at,
        data_as_of,
        content_value,
        LAG(data_as_of)    OVER (PARTITION BY load_group ORDER BY logged_at, run_log_id) AS previous_as_of,
        LAG(content_value) OVER (PARTITION BY load_group ORDER BY logged_at, run_log_id) AS previous_value
    FROM meta.run_log
    WHERE object_name = 'gold.fact_workcentre_day'
      AND data_as_of IS NOT NULL
)
SELECT
    load_group,
    cycle_id,
    status,
    available_at,
    data_as_of,
    DATEDIFF(SECOND, data_as_of, available_at) / 60.0 AS minutes_behind,
    CASE
        WHEN previous_as_of IS NULL THEN 0                          -- first row of the series: nothing to compare
        WHEN data_as_of <> previous_as_of THEN 1                    -- newer data arrived
        WHEN content_value <> previous_value THEN 1                 -- same stamp, different content
        ELSE 0
    END AS data_moved
FROM gold;
GO

-- 1. Pipeline latency = the SLA: only the cycles that carried new data.
CREATE OR ALTER VIEW meta.v_sla_pipeline_latency
AS
SELECT
    load_group,
    cycle_id,
    available_at,
    data_as_of,
    minutes_behind AS latency_minutes,
    CASE WHEN minutes_behind > 20 THEN 1 ELSE 0 END AS over_limit
FROM meta.v_sla_gold_cycles
WHERE data_moved = 1;
GO

-- 2. Data age: every cycle. High on a quiet night, and that is not a breach.
CREATE OR ALTER VIEW meta.v_sla_data_age
AS
SELECT
    load_group,
    cycle_id,
    available_at,
    data_as_of,
    minutes_behind AS data_age_minutes,
    data_moved
FROM meta.v_sla_gold_cycles;
GO

-- Failed cycles, on their own: failed at the end, or started and never closed (older than 30 minutes).
CREATE OR ALTER VIEW meta.v_sla_failed_cycles
AS
SELECT
    load_group,
    cycle_id,
    started_at,
    ended_at,
    CASE WHEN status = 'failed' THEN 'failed' ELSE 'never finished' END AS outcome,
    message
FROM meta.cycle_run
WHERE status = 'failed'
   OR (status = 'running' AND started_at < DATEADD(MINUTE, -30, SYSUTCDATETIME()));
GO

-- One line per load group and day: the SLA verdict with the other two measures next to it.
-- Read it with: SELECT * FROM meta.v_sla_day_summary ORDER BY day_utc DESC;
CREATE OR ALTER VIEW meta.v_sla_day_summary
AS
WITH latency AS
(
    SELECT load_group, CAST(available_at AS DATE) AS day_utc,
           COUNT(*) AS moved_cycles,
           MIN(latency_minutes) AS min_latency_minutes,
           MAX(latency_minutes) AS max_latency_minutes,
           SUM(over_limit) AS cycles_over_20_minutes
    FROM meta.v_sla_pipeline_latency
    GROUP BY load_group, CAST(available_at AS DATE)
),
age AS
(
    SELECT load_group, CAST(available_at AS DATE) AS day_utc,
           COUNT(*) AS gold_cycles,
           MAX(data_age_minutes) AS max_data_age_minutes
    FROM meta.v_sla_data_age
    GROUP BY load_group, CAST(available_at AS DATE)
),
failed AS
(
    SELECT load_group, CAST(started_at AS DATE) AS day_utc, COUNT(*) AS failed_cycles
    FROM meta.v_sla_failed_cycles
    GROUP BY load_group, CAST(started_at AS DATE)
),
days AS
(
    -- a day with failed cycles and no Gold row still gets its line
    SELECT load_group, day_utc FROM age
    UNION
    SELECT load_group, day_utc FROM failed
)
SELECT
    days.load_group,
    days.day_utc,
    ISNULL(age.gold_cycles, 0) AS gold_cycles,
    ISNULL(latency.moved_cycles, 0) AS moved_cycles,
    latency.min_latency_minutes,
    latency.max_latency_minutes,
    ISNULL(latency.cycles_over_20_minutes, 0) AS cycles_over_20_minutes,
    age.max_data_age_minutes,
    ISNULL(failed.failed_cycles, 0) AS failed_cycles,
    CASE WHEN ISNULL(latency.cycles_over_20_minutes, 0) = 0 THEN 'within SLA' ELSE 'SLA breached' END AS sla_verdict
FROM days
LEFT JOIN age     ON age.load_group     = days.load_group AND age.day_utc     = days.day_utc
LEFT JOIN latency ON latency.load_group = days.load_group AND latency.day_utc = days.day_utc
LEFT JOIN failed  ON failed.load_group  = days.load_group AND failed.day_utc  = days.day_utc;
GO
