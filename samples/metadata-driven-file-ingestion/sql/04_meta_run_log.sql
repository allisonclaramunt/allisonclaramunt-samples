-- =============================================================================
-- meta.run_log + meta.usp_log_file_failure
-- A failed file writes its own row (folder, file, error) and fails only its own
-- ForEach iteration. The other files of the load group keep loading.
-- =============================================================================

-- Step 1: the log table.
IF OBJECT_ID(N'meta.run_log', N'U') IS NULL
BEGIN
    CREATE TABLE meta.run_log
    (
        run_log_id       BIGINT IDENTITY(1, 1) NOT NULL,
        logged_at_utc    DATETIME2(0)    NOT NULL
            CONSTRAINT df_run_log_logged_at DEFAULT (SYSUTCDATETIME()),
        pipeline_run_id  NVARCHAR(100)   NOT NULL,
        load_group       NVARCHAR(100)   NOT NULL,
        file_id          INT             NOT NULL,
        file_key         NVARCHAR(100)   NOT NULL,
        folder_path      NVARCHAR(400)   NOT NULL,
        status           VARCHAR(20)     NOT NULL,  -- FAILED for now; room for LOADED later
        error_message    NVARCHAR(MAX)   NULL,
        CONSTRAINT pk_run_log PRIMARY KEY (run_log_id)
    );
END;
GO

-- Step 2: the procedure the pipeline calls when a file fails.
CREATE OR ALTER PROCEDURE meta.usp_log_file_failure
    @pipeline_run_id  NVARCHAR(100),
    @load_group       NVARCHAR(100),
    @file_id          INT,
    @file_key         NVARCHAR(100),
    @folder_path      NVARCHAR(400),
    @error_message    NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;

    INSERT INTO meta.run_log
        (pipeline_run_id, load_group, file_id, file_key, folder_path, status, error_message)
    VALUES
        (@pipeline_run_id, @load_group, @file_id, @file_key, @folder_path, 'FAILED', @error_message);
END;
GO
