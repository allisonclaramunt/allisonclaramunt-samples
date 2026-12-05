-- Checks on gold.dim_change_band, read-only, on the SQL analytics endpoint of lh_gold.
-- Run them after nb_build_change_bands; every query must return 0 rows.
-- The notebook already refuses wrong bands before it writes; these checks prove the table that the model reads.

-- 1. Gaps and overlaps: in each group, the range bands ordered by lower limit must chain
--    (each upper limit is the next band's lower limit; an empty lower limit sorts first).
WITH ranges AS (
    SELECT band_group,
           band_name,
           lower_value,
           upper_value,
           LEAD(lower_value) OVER (PARTITION BY band_group
                                   ORDER BY CASE WHEN lower_value IS NULL THEN 0 ELSE 1 END, lower_value) AS next_lower,
           LEAD(band_name)   OVER (PARTITION BY band_group
                                   ORDER BY CASE WHEN lower_value IS NULL THEN 0 ELSE 1 END, lower_value) AS next_band
    FROM   gold.dim_change_band
    WHERE  band_kind = 'range'
)
SELECT band_group,
       band_name,
       next_band,
       upper_value,
       next_lower,
       CASE WHEN upper_value < next_lower THEN 'gap' ELSE 'overlap' END AS problem
FROM   ranges
WHERE  next_band IS NOT NULL
  AND  (upper_value IS NULL OR next_lower IS NULL OR upper_value <> next_lower);

-- 2. Open ends: exactly one range band open below and one open above, per group.
SELECT band_group,
       SUM(CASE WHEN lower_value IS NULL THEN 1 ELSE 0 END) AS open_below,
       SUM(CASE WHEN upper_value IS NULL THEN 1 ELSE 0 END) AS open_above
FROM   gold.dim_change_band
WHERE  band_kind = 'range'
GROUP  BY band_group
HAVING SUM(CASE WHEN lower_value IS NULL THEN 1 ELSE 0 END) <> 1
    OR SUM(CASE WHEN upper_value IS NULL THEN 1 ELSE 0 END) <> 1;

-- 3. Exactly one zero band per group, at most one blank band, and neither with limits.
SELECT band_group,
       SUM(CASE WHEN band_kind = 'zero'  THEN 1 ELSE 0 END) AS zero_bands,
       SUM(CASE WHEN band_kind = 'blank' THEN 1 ELSE 0 END) AS blank_bands,
       SUM(CASE WHEN band_kind <> 'range' AND (lower_value IS NOT NULL OR upper_value IS NOT NULL) THEN 1 ELSE 0 END) AS limits_on_zero_or_blank
FROM   gold.dim_change_band
GROUP  BY band_group
HAVING SUM(CASE WHEN band_kind = 'zero'  THEN 1 ELSE 0 END) <> 1
    OR SUM(CASE WHEN band_kind = 'blank' THEN 1 ELSE 0 END) > 1
    OR SUM(CASE WHEN band_kind <> 'range' AND (lower_value IS NOT NULL OR upper_value IS NOT NULL) THEN 1 ELSE 0 END) > 0;

-- 4. One slicer position per band.
SELECT band_group, band_sort, COUNT(*) AS bands
FROM   gold.dim_change_band
GROUP  BY band_group, band_sort
HAVING COUNT(*) > 1;
