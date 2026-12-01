"""The sheet lands raw: every column as text, blanks as "", only the column names made Delta-safe."""

from datetime import datetime

from pyspark.sql.types import StringType

BUDGET_HEADER = ["Fiscal Year", "Cost Center", "Account", "Amount", "Share", "Approved On", "Comment"]
BUDGET_ROWS = [
    ["FY2026", "0000100023", 4000, 1250, 0.25, datetime(2026, 1, 5), "X"],
    ["FY2026", "0000100024", 4000, 980, 0.5, datetime(2026, 1, 6), None],
    [None, None, None, None, None, None, None],   # an empty, formatted row: dropped
    ["FY2026", "0000200010", 4100, 0, 1, datetime(2026, 1, 7), ""],
]


def test_every_column_is_read_as_text(spark, nb, make_workbook):
    path = make_workbook("planning/budget", "FY2026_Budget.xlsx", "Budget", BUDGET_HEADER, BUDGET_ROWS)

    pdf = nb.read_sheet_as_text(str(path), "Budget", 1)
    df = nb.to_text_dataframe(spark, pdf)
    rows = [row.asDict() for row in df.collect()]

    # Step 1: every Spark column is a string.
    assert {field.dataType for field in df.schema.fields} == {StringType()}
    # Step 2: numbers keep their written form, leading zeros survive, blanks are "" (not NULL).
    assert len(rows) == 3
    first, second = rows[0], rows[1]
    assert first["Cost_Center"] == "0000100023"
    assert first["Account"] == "4000"
    assert first["Amount"] == "1250"
    assert first["Share"] == "0.25"
    assert first["Approved_On"].startswith("2026-01-05")
    assert first["Comment"] == "X"
    assert second["Comment"] == ""


def test_header_row_below_title_lines(spark, nb, make_workbook):
    path = make_workbook(
        "sales/prices", "Price_List_2026-11.xlsx", "Prices",
        ["Material", "Currency", "Price"],
        [["000000000000400100", "EUR", 12.5], ["000000000000400200", "EUR", 7]],
        title_lines=[["Price list Northwind"], ["Valid from the first of the month"]],
    )

    pdf = nb.read_sheet_as_text(str(path), "Prices", 3)

    assert list(pdf.columns) == ["Material", "Currency", "Price"]
    assert pdf["Material"].tolist() == ["000000000000400100", "000000000000400200"]
    assert pdf["Price"].tolist() == ["12.5", "7"]


def test_column_names_made_delta_safe_and_kept_in_order(nb):
    names = ["Year", "Cost Center", "Unnamed: 2", "Value", "Value.1", "Qty (PC)"]

    assert nb.clean_column_names(names) == ["Year", "Cost_Center", "column_3", "Value", "Value_1", "Qty__PC_"]


def test_header_only_sheet_gives_an_empty_text_table(spark, nb, make_workbook):
    path = make_workbook("planning/budget", "FY2027_Budget.xlsx", "Budget", ["Fiscal Year", "Amount"], [])

    df = nb.to_text_dataframe(spark, nb.read_sheet_as_text(str(path), "Budget", 1))

    assert df.columns == ["Fiscal_Year", "Amount"]
    assert df.count() == 0


def test_lineage_columns_are_added_at_the_end(spark, nb, catalog, make_workbook, load_row, row_for):
    make_workbook("planning/budget", "FY2026_Budget.xlsx", "Budget", BUDGET_HEADER, BUDGET_ROWS)

    result = load_row(row_for("budget"))
    df = catalog.get("file_budget").df

    assert result["status"] == "loaded"
    assert df.columns[-3:] == ["_source_file", "_source_tag", "_loaded_at"]
    lineage = {(row["_source_file"], row["_source_tag"], row["_loaded_at"]) for row in df.collect()}
    assert lineage == {("FY2026_Budget.xlsx", "FY2026", "2026-01-15T06:00:00Z")}
