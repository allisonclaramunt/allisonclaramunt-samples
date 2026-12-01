-- =============================================================================
-- meta.v_file_orchestration
-- What pl_load_files reads: the active files of a load group, one row per file.
-- The pipeline filters on load_group and passes each row to nb_load_file.
--
-- Example:
--   SELECT * FROM meta.v_file_orchestration WHERE load_group = N'planning';
-- =============================================================================

CREATE OR ALTER VIEW meta.v_file_orchestration
AS
SELECT
    g.load_group,
    r.file_id,
    r.file_key,
    r.folder_path,
    r.file_name_pattern,
    r.sheet_name,
    r.header_row,
    r.target_table,
    r.load_mode,
    ISNULL(r.source_tag_rule, N'') AS source_tag_rule   -- the notebook reads '' as "file name without extension"
FROM meta.load_group_file AS g
JOIN meta.file_registry AS r
    ON r.file_id = g.file_id
WHERE g.is_active = 1      -- the link is active
  AND r.is_active = 1;     -- and the file itself is active
GO
