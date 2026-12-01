/*
    04_permission_history.sql  -  database sqldb_meta

    Who can see what, and since when: an SCD2 history of workspace and dataset permissions.
    - meta.permission_snapshot holds the latest scan (replaced on each scan);
    - meta.usp_load_permission_history turns the scan into versions in meta.permission_history;
    - meta.v_permission_changes lists every grant, change and revoke.

    Key of one permission: item_type + item_id + principal_id.
    Guards:
      - a workspace scanned twice in one snapshot is kept once (duplicate scans);
      - a unique filtered index allows only one current row per key.
*/

-- Step 1: the latest scan
IF OBJECT_ID('meta.permission_snapshot', 'U') IS NULL
BEGIN
    CREATE TABLE meta.permission_snapshot
    (
        item_type       VARCHAR(20)    NOT NULL,   -- workspace or dataset
        item_id         VARCHAR(64)    NOT NULL,
        item_name       NVARCHAR(256)  NOT NULL,
        principal_id    VARCHAR(64)    NOT NULL,
        principal_name  NVARCHAR(256)  NOT NULL,
        principal_type  VARCHAR(20)    NOT NULL,   -- user, group or service_principal
        access_right    VARCHAR(30)    NOT NULL,   -- for example Admin, Member, Contributor, Viewer, Read, ReadWrite
        scanned_at      DATETIME2(0)   NOT NULL,

        CONSTRAINT ck_permission_snapshot_item CHECK (item_type IN ('workspace', 'dataset'))
    );
END;
GO

-- Step 2: the history, one row per version
IF OBJECT_ID('meta.permission_history', 'U') IS NULL
BEGIN
    CREATE TABLE meta.permission_history
    (
        permission_version_id  BIGINT IDENTITY(1, 1) NOT NULL,
        item_type              VARCHAR(20)    NOT NULL,
        item_id                VARCHAR(64)    NOT NULL,
        item_name              NVARCHAR(256)  NOT NULL,
        principal_id           VARCHAR(64)    NOT NULL,
        principal_name         NVARCHAR(256)  NOT NULL,
        principal_type         VARCHAR(20)    NOT NULL,
        access_right           VARCHAR(30)    NOT NULL,
        valid_from             DATETIME2(0)   NOT NULL,
        valid_to               DATETIME2(0)   NOT NULL CONSTRAINT df_permission_history_valid_to DEFAULT ('9999-12-31'),
        is_current             BIT            NOT NULL CONSTRAINT df_permission_history_is_current DEFAULT (1),

        CONSTRAINT pk_permission_history PRIMARY KEY (permission_version_id),
        CONSTRAINT ck_permission_history_dates CHECK (valid_to > valid_from)
    );

    -- No key may have two current rows
    CREATE UNIQUE INDEX ux_permission_history_current
        ON meta.permission_history (item_type, item_id, principal_id)
        WHERE is_current = 1;
END;
GO

-- Step 3: load one scan into the history
CREATE OR ALTER PROCEDURE meta.usp_load_permission_history
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE @snapshot_at DATETIME2(0) = (SELECT MAX(scanned_at) FROM meta.permission_snapshot);

    -- An empty scan would revoke everybody: stop instead
    IF @snapshot_at IS NULL
        THROW 50041, 'The permission snapshot is empty; the history was not changed.', 1;

    -- 3a: one row per key (a workspace listed twice is scanned twice)
    SELECT item_type, item_id, item_name, principal_id, principal_name, principal_type, access_right
    INTO   #scan
    FROM
    (
        SELECT s.*,
               ROW_NUMBER() OVER (PARTITION BY s.item_type, s.item_id, s.principal_id
                                  ORDER BY s.scanned_at DESC, s.access_right) AS row_in_key
        FROM   meta.permission_snapshot AS s
    ) AS ranked
    WHERE  row_in_key = 1;

    BEGIN TRANSACTION;

    -- 3b: close current rows whose right changed or that are no longer in the scan
    UPDATE h
    SET    h.valid_to   = @snapshot_at,
           h.is_current = 0
    FROM   meta.permission_history AS h
    LEFT JOIN #scan AS s
           ON  s.item_type    = h.item_type
           AND s.item_id      = h.item_id
           AND s.principal_id = h.principal_id
    WHERE  h.is_current = 1
      AND  (s.principal_id IS NULL OR s.access_right <> h.access_right);

    -- 3c: open a version for every key that is new or just changed
    INSERT INTO meta.permission_history
        (item_type, item_id, item_name, principal_id, principal_name, principal_type, access_right, valid_from)
    SELECT s.item_type, s.item_id, s.item_name, s.principal_id, s.principal_name, s.principal_type,
           s.access_right, @snapshot_at
    FROM   #scan AS s
    WHERE  NOT EXISTS
    (
        SELECT 1
        FROM   meta.permission_history AS h
        WHERE  h.item_type    = s.item_type
          AND  h.item_id      = s.item_id
          AND  h.principal_id = s.principal_id
          AND  h.is_current   = 1
    );

    COMMIT TRANSACTION;
END;
GO

-- Step 4: every change, in plain words
CREATE OR ALTER VIEW meta.v_permission_changes
AS
WITH versions AS
(
    SELECT h.*,
           LAG(h.access_right) OVER (PARTITION BY h.item_type, h.item_id, h.principal_id ORDER BY h.valid_from) AS previous_access_right,
           LAG(h.valid_to)     OVER (PARTITION BY h.item_type, h.item_id, h.principal_id ORDER BY h.valid_from) AS previous_valid_to,
           LEAD(h.valid_from)  OVER (PARTITION BY h.item_type, h.item_id, h.principal_id ORDER BY h.valid_from) AS next_valid_from
    FROM   meta.permission_history AS h
)
-- A version that starts right where the previous one ended is a change; otherwise it is a (re)grant
SELECT item_type, item_id, item_name, principal_id, principal_name, principal_type,
       valid_from AS changed_at,
       CASE WHEN previous_valid_to = valid_from THEN 'changed' ELSE 'granted' END AS change_type,
       CASE WHEN previous_valid_to = valid_from THEN previous_access_right END    AS access_right_before,
       access_right                                                               AS access_right_after
FROM   versions
UNION ALL
-- A closed version with no version right after it is a revoke
SELECT item_type, item_id, item_name, principal_id, principal_name, principal_type,
       valid_to     AS changed_at,
       'revoked'    AS change_type,
       access_right AS access_right_before,
       NULL         AS access_right_after
FROM   versions
WHERE  is_current = 0
  AND  (next_valid_from IS NULL OR next_valid_from > valid_to);
GO

-- Example: changes of the last 30 days
-- SELECT * FROM meta.v_permission_changes WHERE changed_at >= DATEADD(DAY, -30, SYSUTCDATETIME()) ORDER BY changed_at DESC;
