-- =============================================================================
-- Onboarding a new file: two rows, no code change.
-- Example: a yearly freight-rates workbook joins the sales load group.
-- The next run of pl_load_files with load_group = 'sales' picks it up.
-- =============================================================================

-- Step 1: register the file (guarded, explicit ID).
IF NOT EXISTS (SELECT 1 FROM meta.file_registry WHERE file_id = 6)
BEGIN
    INSERT INTO meta.file_registry
        (file_id, file_key, folder_path, file_name_pattern, sheet_name, header_row,
         target_table, load_mode, source_tag_rule, is_active, description)
    VALUES
        (6, N'freight_rates', N'sales/freight', N'^Freight_Rates_\d{4}\.xlsx$', N'Rates', 1,
         N'file_freight_rates', 'REPLACE', N'_(\d{4})\.xlsx$', 1, N'Freight rates per lane and year');
END;
GO

-- Step 2: link it to its load group.
IF NOT EXISTS (SELECT 1 FROM meta.load_group_file WHERE load_group = N'sales' AND file_id = 6)
BEGIN
    INSERT INTO meta.load_group_file (load_group, file_id, is_active)
    VALUES (N'sales', 6, 1);
END;
GO

-- Step 3: verify. Expected: one row for freight_rates.
SELECT * FROM meta.v_file_orchestration WHERE file_id = 6;
GO

-- Rollback (run only if needed): deactivate, keep the row for the history.
-- UPDATE meta.file_registry SET is_active = 0 WHERE file_id = 6;
