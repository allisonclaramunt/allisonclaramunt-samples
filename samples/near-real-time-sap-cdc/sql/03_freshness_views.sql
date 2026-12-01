-- 03_freshness_views.sql
-- Freshness statistics over the trailing 24 hours, from meta.run_log.
-- The objective: no gap over 20 minutes between two Gold refreshes.
-- It measures the delivery window, not the age of the data, and reports the worst case next to the median.
-- A skipped cycle is not a refresh: a quiet night shows as one long gap, so read these over a working day.

-- Every window between two Gold refreshes.
CREATE OR ALTER VIEW meta.v_gold_refresh_gaps
AS
WITH refreshes AS
(
    SELECT
        object_name,
        logged_at,
        LAG(logged_at) OVER (PARTITION BY object_name ORDER BY logged_at) AS previous_logged_at
    FROM meta.run_log
    WHERE object_name = 'gold.fact_workcentre_day'
      AND status = 'refreshed'
      AND logged_at >= DATEADD(HOUR, -24, SYSUTCDATETIME())
)
SELECT
    object_name,
    previous_logged_at AS window_start,
    logged_at          AS window_end,
    DATEDIFF(SECOND, previous_logged_at, logged_at) / 60.0 AS gap_minutes
FROM refreshes
WHERE previous_logged_at IS NOT NULL;
GO

-- "Are we within 20 minutes?": median, max and the number of windows over the limit.
CREATE OR ALTER VIEW meta.v_freshness_summary
AS
SELECT DISTINCT
    object_name,
    COUNT(*) OVER (PARTITION BY object_name) AS windows,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY gap_minutes) OVER (PARTITION BY object_name) AS median_gap_minutes,
    MAX(gap_minutes) OVER (PARTITION BY object_name) AS max_gap_minutes,
    SUM(CASE WHEN gap_minutes > 20 THEN 1 ELSE 0 END) OVER (PARTITION BY object_name) AS windows_over_20_minutes
FROM meta.v_gold_refresh_gaps;
GO

-- The windows themselves, to see when and how long each breach was.
-- Read it with: SELECT * FROM meta.v_freshness_breaches ORDER BY gap_minutes DESC;
CREATE OR ALTER VIEW meta.v_freshness_breaches
AS
SELECT
    object_name,
    window_start,
    window_end,
    gap_minutes
FROM meta.v_gold_refresh_gaps
WHERE gap_minutes > 20;
GO
