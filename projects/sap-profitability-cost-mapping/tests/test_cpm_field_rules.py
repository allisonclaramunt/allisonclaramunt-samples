"""The three rules of the field-code lookup (empty = 0, missing = warning, duplicate = error), the excluded
fields, and the margins, on tiny SAP-shaped frames."""

from decimal import Decimal

import pytest
from pyspark.sql.types import StringType, StructField, StructType

COLUMNS = ["document_number_BELNR", "period_PERIO", "currency_type_PALEDGER", "ex_factory_sales_VV010",
           "raw_material_other_VV210", "not_set_VV211", "not_set_VV216", "not_set_VV221", "not_set_VV270",
           "production_costs_VV300", "fixed_production_costs_VV310"]
KPI_ROWS = [
    {"kpi_name": "ex_factory_sales", "source_system": "SYS_B", "sap_field": "VV010", "sign": 1},
    {"kpi_name": "material_costs", "source_system": "SYS_B", "sap_field": "VV210", "sign": -1},
    {"kpi_name": "material_costs", "source_system": "SYS_B", "sap_field": "VV211", "sign": -1},
    {"kpi_name": "material_costs", "source_system": "SYS_B", "sap_field": "VV216", "sign": -1},
    {"kpi_name": "raw_material_costs", "source_system": "SYS_B", "sap_field": "VV210", "sign": -1},
    {"kpi_name": "production_costs", "source_system": "SYS_B", "sap_field": "VV300", "sign": -1},
    {"kpi_name": "fixed_production_costs", "source_system": "SYS_B", "sap_field": "VV310", "sign": -1},
]


def frame(spark, rows, columns=COLUMNS):
    schema = StructType([StructField(name, StringType(), True) for name in columns])
    return spark.createDataFrame(rows, schema)


def one_row(df, column):
    return df.select(column).collect()[0][0]


def test_sap_field_of_and_lookup(transform_nb):
    assert transform_nb.sap_field_of("not_set_VV216") == "VV216"
    assert transform_nb.find_column_by_sap_field(["not_set_VV216", "packaging_VV215"], "VV216") == "not_set_VV216"
    assert transform_nb.find_column_by_sap_field(["packaging_VV215"], "VV216") is None


def test_long_name_does_not_matter(spark, transform_nb):
    row = ("0000500001", "2025001", "01", "1000.00", "100.00", "50.00", "25.00", "999.00", "12.00", "150.00", "50.00")
    renamed = [c.replace("not_set_VV216", "fire_blocker_VV216") for c in COLUMNS]
    a, _ = transform_nb.transform_profitability(frame(spark, [row]), KPI_ROWS, "SYS_B")
    b, _ = transform_nb.transform_profitability(frame(spark, [row], renamed), KPI_ROWS, "SYS_B")
    assert one_row(a, "material_costs") == one_row(b, "material_costs") == Decimal("-175.00")


def test_fields_outside_the_kpi_are_not_counted(spark, transform_nb):
    # trade goods (VV221 = 999) and material overhead (VV270 = 12) are in the row, not in the KPI
    row = ("0000500001", "2025001", "01", "1000.00", "100.00", "50.00", "25.00", "999.00", "12.00", "150.00", "50.00")
    gold, _ = transform_nb.transform_profitability(frame(spark, [row]), KPI_ROWS, "SYS_B")
    assert one_row(gold, "material_costs") == Decimal("-175.00")


def test_empty_values_count_as_zero(spark, transform_nb):
    row = ("0000500002", "2025001", "01", "1000.00", "", "50.00", "", "", "", "150.00", "50.00")
    gold, warnings = transform_nb.transform_profitability(frame(spark, [row]), KPI_ROWS, "SYS_B")
    assert one_row(gold, "material_costs") == Decimal("-50.00")
    assert one_row(gold, "raw_material_costs") == Decimal("0.00")
    assert warnings == []


def test_a_missing_field_warns_and_the_others_are_still_added(spark, transform_nb, caplog):
    columns = [c for c in COLUMNS if c != "not_set_VV216"]
    row = ("0000500003", "2025001", "01", "1000.00", "100.00", "50.00", "999.00", "12.00", "150.00", "50.00")
    with caplog.at_level("WARNING"):
        gold, warnings = transform_nb.transform_profitability(frame(spark, [row], columns), KPI_ROWS, "SYS_B")
    assert one_row(gold, "material_costs") == Decimal("-150.00")
    assert warnings == ["SAP field VV216 not found in the data: it is not added."]
    assert "VV216" in caplog.text


def test_two_columns_for_one_field_stop_the_run(spark, transform_nb):
    columns = COLUMNS + ["fire_blocker_VV216"]
    row = ("0000500004", "2025001", "01", "1000.00", "100.00", "50.00", "25.00", "999.00", "12.00", "150.00", "50.00", "25.00")
    with pytest.raises(ValueError, match="More than one column for SAP field VV216"):
        transform_nb.transform_profitability(frame(spark, [row], columns), KPI_ROWS, "SYS_B")


def test_margins_are_built_on_the_kpis(spark, transform_nb):
    row = ("0000500005", "2025004", "02", "1000.00", "100.00", "50.00", "250.00", "", "", "150.00", "50.00")
    gold, _ = transform_nb.transform_profitability(frame(spark, [row]), KPI_ROWS, "SYS_B")
    result = gold.collect()[0]
    assert result["material_costs"] == Decimal("-400.00")
    assert result["material_margin"] == Decimal("600.00")
    assert result["net_contribution"] == Decimal("450.00")
    assert result["gross_margin"] == Decimal("400.00")
    assert result["fiscal_year"] == 2025
    assert result["source_system"] == "SYS_B"


def test_a_credit_note_gives_a_positive_cost(spark, transform_nb):
    row = ("0000500006", "2025012", "01", "-1000.00", "-100.00", "-50.00", "-25.00", "", "", "-150.00", "-50.00")
    gold, _ = transform_nb.transform_profitability(frame(spark, [row]), KPI_ROWS, "SYS_B")
    assert one_row(gold, "material_costs") == Decimal("175.00")
    assert one_row(gold, "material_margin") == Decimal("-825.00")
