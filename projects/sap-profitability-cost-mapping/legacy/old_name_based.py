"""The transformation as it was BEFORE the fix, kept only so the tests can reproduce the fault.

It finds the cost columns by their Silver NAME:
- SYS_A: an explicit list of Silver column names;
- SYS_B: every column whose name starts with "material_costs_".

Both break silently when the column map is regenerated with new long names: a name that is not
there any more is simply not added, and the SYS_B sum over "no columns" is 0. Nothing fails, nothing warns.

Example (after the rename of the SYS_B columns to "not_set_VV216" and so on):
    old_material_costs(df_sys_b, "SYS_B") -> 0 on every row
"""

from functools import reduce

from pyspark.sql import functions as F

SYS_A_MATERIAL_MINUS = ["raw_material_VV200", "purchased_parts_VV205", "components_VV210", "packaging_VV215"]
SYS_A_MATERIAL_PLUS = ["material_cost_credit_VV290"]
SYS_B_MATERIAL_PREFIX = "material_costs_"


def _sum_by_name(df, names):
    """Sum of the named columns that exist; an empty value counts as 0. Names that are gone are skipped silently."""
    present = [name for name in names if name in df.columns]
    return reduce(lambda total, name: total + F.coalesce(F.col(name), F.lit(0)), present, F.lit(0))


def old_material_costs(df, source_system):
    """Material costs found by column name (the old way)."""
    if source_system == "SYS_A":
        return _sum_by_name(df, SYS_A_MATERIAL_PLUS) - _sum_by_name(df, SYS_A_MATERIAL_MINUS)
    prefixed = [name for name in df.columns if name.startswith(SYS_B_MATERIAL_PREFIX)]
    return -_sum_by_name(df, prefixed)


def old_transform_profitability(nb, silver_df, kpi_rows, source_system):
    """The old transformation: the new notebook's steps, except that material costs are found by name.

    nb = the loaded nb_transform_profitability notebook (its helpers are reused for everything else).
    Returns (gold_df, warnings) like the new one, so both can be compared column by column.
    """
    gold_df, warnings = nb.transform_profitability(silver_df, kpi_rows, source_system)
    # Gold keeps every Silver column under the same name and type, so the old expression runs on Gold directly.
    old_costs = old_material_costs(gold_df, source_system).cast(nb.AMOUNT_TYPE)
    gold_df = nb.add_margins(gold_df.withColumn("material_costs", old_costs))
    return gold_df, warnings
