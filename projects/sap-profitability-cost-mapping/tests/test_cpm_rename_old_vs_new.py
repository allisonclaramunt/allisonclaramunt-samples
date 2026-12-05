"""The fault and the fix: the old name-based calculation breaks silently when the column map is regenerated;
the new one picks the fields by SAP field code and gives the same figures under both names."""

from decimal import Decimal

from checks.local_inputs import AFTER_RENAME, BEFORE_RENAME


def by_key(df, column):
    """{(document, currency type): value} of one column."""
    return {(row["document_number_BELNR"], row["currency_type_PALEDGER"]): row[column]
            for row in df.select("document_number_BELNR", "currency_type_PALEDGER", column).collect()}


def test_old_version_works_before_the_rename(silver, old_transform, transform_nb, kpi_rows):
    df = silver("SYS_B", BEFORE_RENAME)
    old, _ = old_transform(df, kpi_rows, "SYS_B")
    new, _ = transform_nb.transform_profitability(df, kpi_rows, "SYS_B")
    assert by_key(old, "material_costs") == by_key(new, "material_costs")
    # one full row, by hand: -(VV210 + ... + VV220) of document 0000500001, group currency
    assert by_key(new, "material_costs")[("0000500001", "01")] == Decimal("-750.93")


def test_old_version_gives_zero_on_every_sys_b_row_after_the_rename(silver, old_transform, kpi_rows):
    old, warnings = old_transform(silver("SYS_B", AFTER_RENAME), kpi_rows, "SYS_B")
    costs = by_key(old, "material_costs")
    assert len(costs) == 16
    assert set(costs.values()) == {Decimal("0.00")}
    # silent: no warning, no error, and the margin equals sales
    assert warnings == []
    margin, sales = by_key(old, "material_margin"), by_key(old, "ex_factory_sales")
    assert margin == sales


def test_new_version_gives_the_same_figures_under_both_names(silver, transform_nb, kpi_rows):
    before, _ = transform_nb.transform_profitability(silver("SYS_B", BEFORE_RENAME), kpi_rows, "SYS_B")
    after, warnings = transform_nb.transform_profitability(silver("SYS_B", AFTER_RENAME), kpi_rows, "SYS_B")
    assert warnings == []
    for column in ["material_costs", "raw_material_costs", "material_margin", "net_contribution", "gross_margin"]:
        assert by_key(before, column) == by_key(after, column)
    non_zero = [v for v in by_key(after, "material_costs").values() if v != 0]
    assert len(non_zero) == 14  # the two rows of the document with no material posted stay 0


def test_other_system_is_identical_in_old_and_new(silver, old_transform, transform_nb, kpi_rows):
    df = silver("SYS_A", AFTER_RENAME)
    old, _ = old_transform(df, kpi_rows, "SYS_A")
    new, _ = transform_nb.transform_profitability(df, kpi_rows, "SYS_A")
    assert old.columns == new.columns
    assert sorted(old.collect()) == sorted(new.collect())


def test_old_and_new_have_the_same_schema(silver, old_transform, transform_nb, kpi_rows):
    df = silver("SYS_B", AFTER_RENAME)
    old, _ = old_transform(df, kpi_rows, "SYS_B")
    new, _ = transform_nb.transform_profitability(df, kpi_rows, "SYS_B")
    # same names, types and order (nullability flags may differ between the two expressions)
    assert [(f.name, f.dataType) for f in old.schema] == [(f.name, f.dataType) for f in new.schema]
    assert old.count() == new.count() == 16


def test_committed_snapshots_match_a_fresh_build(spark, load_notebook):
    """data/snapshots/ is exactly what checks/make_snapshots.py builds today."""
    from checks import local_inputs as inputs
    from checks.make_snapshots import build_snapshots
    reconcile_nb = load_notebook(inputs.FABRIC / "nb_reconcile_snapshots.Notebook")
    keys = inputs.read_rule()["key_columns"]
    before, after = build_snapshots(spark, load_notebook)
    assert reconcile_nb.read_snapshot_csv(str(inputs.DATA / "snapshots" / "before"), keys) == before
    assert reconcile_nb.read_snapshot_csv(str(inputs.DATA / "snapshots" / "after"), keys) == after
