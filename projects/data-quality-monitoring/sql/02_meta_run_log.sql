/*
    02_meta_run_log.sql  -  database sqldb_meta

    Pipeline run log: one row per pipeline run, opened at the start and closed at the end.
    - status uses one fixed vocabulary: Running, OK, Failed (no mixed labels for the same state);
    - the pipeline closes the row on success AND on failure, so a run that failed early does not stay "Running";
    - meta.v_run_log_open lists runs that were never closed, which is itself a monitoring finding.
    Times are UTC.
*/

-- Step 1: table
IF OBJECT_ID('meta.run_log', 'U') IS NULL
BEGIN
    CREATE TABLE meta.run_log
    (
        run_log_id     BIGINT IDENTITY(1, 1) NOT NULL,
        run_id         VARCHAR(64)     NOT NULL,   -- the pipeline run id
        pipeline_name  VARCHAR(128)    NOT NULL,
        started_at     DATETIME2(0)    NOT NULL,
        ended_at       DATETIME2(0)    NULL,
        status         VARCHAR(10)     NOT NULL,
        message        NVARCHAR(2000)  NULL,

        CONSTRAINT pk_run_log PRIMARY KEY (run_log_id),
        CONSTRAINT uq_run_log_run UNIQUE (run_id, pipeline_name),
        CONSTRAINT ck_run_log_status CHECK (status IN ('Running', 'OK', 'Failed')),
        CONSTRAINT ck_run_log_end CHECK
            ((status = 'Running' AND ended_at IS NULL) OR (status <> 'Running' AND ended_at IS NOT NULL))
    );
END;
GO

-- Step 2: open a run (first activity of the pipeline)
CREATE OR ALTER PROCEDURE meta.usp_run_log_start
    @run_id        VARCHAR(64),
    @pipeline_name VARCHAR(128)
AS
BEGIN
    SET NOCOUNT ON;

    INSERT INTO meta.run_log (run_id, pipeline_name, started_at, status)
    VALUES (@run_id, @pipeline_name, SYSUTCDATETIME(), 'Running');
END;
GO

-- Step 3: close a run (last activity on the success path and on the failure path)
CREATE OR ALTER PROCEDURE meta.usp_run_log_end
    @run_id        VARCHAR(64),
    @pipeline_name VARCHAR(128),
    @status        VARCHAR(10),
    @message       NVARCHAR(2000) = NULL
AS
BEGIN
    SET NOCOUNT ON;

    IF @status NOT IN ('OK', 'Failed')
        THROW 50011, 'A run ends as OK or Failed.', 1;

    UPDATE meta.run_log
    SET    ended_at = SYSUTCDATETIME(),
           status   = @status,
           message  = @message
    WHERE  run_id = @run_id
      AND  pipeline_name = @pipeline_name
      AND  status = 'Running';

    -- A close with nothing to close means the start was never logged: say so instead of passing silently
    IF @@ROWCOUNT = 0
        THROW 50012, 'No open run to close for this run_id and pipeline.', 1;
END;
GO

-- Step 4: runs still open after 12 hours (a run that died without closing its log)
CREATE OR ALTER VIEW meta.v_run_log_open
AS
SELECT run_id,
       pipeline_name,
       started_at,
       DATEDIFF(HOUR, started_at, SYSUTCDATETIME()) AS hours_open
FROM   meta.run_log
WHERE  status = 'Running'
  AND  started_at < DATEADD(HOUR, -12, SYSUTCDATETIME());
GO
