-- 04_silver_mlv.sql
-- Spark SQL, run in lh_silver: an example Silver materialized lake view.
-- It renames columns only: no filter, no join, no logic. Every source column lands.
-- The column list comes from the meta.column_map rows of AFRU (data/column_map.csv in this sample);
-- nb_refresh_silver_view builds exactly this text when the view is missing.
-- lh_silver.mirror.AFRU is a shortcut to the mirrored Bronze table: no copy.

CREATE MATERIALIZED LAKE VIEW IF NOT EXISTS lh_silver.sap.afru
AS
SELECT
    RUECK AS confirmation_number,
    RMZHL AS confirmation_counter,
    AUFNR AS order_number,
    VORNR AS operation_number,
    ARBPL AS work_centre,
    WERKS AS plant,
    ISM01 AS actual_work,
    ILE01 AS actual_work_unit,
    BUDAT AS posting_date,
    ERSDA AS entry_date,
    STOKZ AS reversal_flag,
    STZHL AS reversed_counter
FROM lh_silver.mirror.AFRU;
