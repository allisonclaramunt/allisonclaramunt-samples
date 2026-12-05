-- =============================================================================
-- Seed rows: five fictitious business files and two load groups.
-- Guarded and idempotent: explicit IDs, each row inserted only when missing,
-- so the script can run again in any environment.
-- Rollback = deactivate the row (is_active = 0), never delete it.
-- =============================================================================

-- Step 1: the files.
INSERT INTO meta.file_registry
    (file_id, file_key, folder_path, file_name_pattern, sheet_name, header_row,
     target_table, load_mode, source_tag_rule, is_active, description)
SELECT v.file_id, v.file_key, v.folder_path, v.file_name_pattern, v.sheet_name, v.header_row,
       v.target_table, v.load_mode, v.source_tag_rule, v.is_active, v.description
FROM (VALUES
    (1, N'budget',         N'planning/budget',    N'^FY\d{4}_Budget\.xlsx$',            N'Budget',   1,
        N'file_budget',         'REPLACE', N'^(FY\d{4})_',                1, N'Yearly budget per cost center; one file per fiscal year'),
    (2, N'forecast',       N'planning/forecast',  N'^FY\d{4}_Forecast_Q[1-4]\.xlsx$',   N'Forecast', 1,
        N'file_forecast',       'REPLACE', N'^(FY\d{4})_Forecast_(Q[1-4])', 1, N'Quarterly forecast; the tag keeps each quarter apart'),
    (3, N'sales_targets',  N'sales/targets',      N'^Sales_Targets_\d{4}\.xlsx$',       N'Targets',  1,
        N'file_sales_targets',  'REPLACE', N'_(\d{4})\.xlsx$',            1, N'Sales targets per year; the years sit side by side'),
    (4, N'price_list',     N'sales/prices',       N'^Price_List.*\.xlsx$',              N'Prices',   3,
        N'file_price_list',     'FULL',    NULL,                          1, N'Current price list; two title rows above the header'),
    (5, N'headcount_plan', N'planning/headcount', N'^Headcount_Plan_\d{4}\.xlsx$',      N'Plan',     1,
        N'file_headcount_plan', 'REPLACE', N'_(\d{4})\.xlsx$',            0, N'Registered but not active yet')
) AS v (file_id, file_key, folder_path, file_name_pattern, sheet_name, header_row,
        target_table, load_mode, source_tag_rule, is_active, description)
WHERE NOT EXISTS (SELECT 1 FROM meta.file_registry AS r WHERE r.file_id = v.file_id);
GO

-- Step 2: the load-group links.
INSERT INTO meta.load_group_file (load_group, file_id, is_active)
SELECT v.load_group, v.file_id, v.is_active
FROM (VALUES
    (N'planning', 1, 1),
    (N'planning', 2, 1),
    (N'planning', 5, 1),   -- linked, but the file itself is inactive: the view leaves it out
    (N'sales',    3, 1),
    (N'sales',    4, 1)
) AS v (load_group, file_id, is_active)
WHERE NOT EXISTS (
    SELECT 1 FROM meta.load_group_file AS g
    WHERE g.load_group = v.load_group AND g.file_id = v.file_id
);
GO

-- Step 3: verification. Expected: planning = budget, forecast; sales = sales_targets, price_list.
SELECT load_group, file_id, file_key, load_mode, target_table
FROM meta.v_file_orchestration
ORDER BY load_group, file_id;
GO
