"""REPLACE and FULL: re-runs never duplicate, yearly files coexist, FULL leaves only the new file."""

TARGETS_HEADER_2025 = ["Year", "Sales Org", "Material", "Target Qty"]
TARGETS_ROWS_2025 = [
    [2025, "1000", "000000000000400100", 120],
    [2025, "1000", "000000000000400200", 80],
    [2025, "2000", "000000000000400100", 45],
]
# Next year's file has one more column: the loader takes it without a code change.
TARGETS_HEADER_2026 = ["Year", "Sales Org", "Material", "Target Qty", "Channel"]
TARGETS_ROWS_2026 = [
    [2026, "1000", "000000000000400100", 130, "Retail"],
    [2026, "2000", "000000000000400300", 60, "Online"],
]

PRICE_HEADER = ["Material", "Currency", "Price"]
PRICE_TITLE = [["Price list Contoso"], [""]]


def tag_counts(catalog, table_name):
    """Rows per source tag. Example: {"2025": 3, "2026": 2}."""
    counts = {}
    for row in catalog.rows(table_name):
        tag = row["_source_tag"]
        counts[tag] = counts.get(tag, 0) + 1
    return counts


def test_reloading_the_same_file_twice_gives_no_duplicates(nb, catalog, make_workbook, load_row, row_for):
    make_workbook("sales/targets", "Sales_Targets_2025.xlsx", "Targets", TARGETS_HEADER_2025, TARGETS_ROWS_2025)
    row = row_for("sales_targets")

    first = load_row(row)
    second = load_row(row)

    assert first["status"] == "loaded" and second["status"] == "loaded"
    assert tag_counts(catalog, "file_sales_targets") == {"2025": 3}


def test_a_corrected_file_replaces_only_its_own_rows(nb, catalog, make_workbook, load_row, row_for):
    row = row_for("sales_targets")
    make_workbook("sales/targets", "Sales_Targets_2025.xlsx", "Targets", TARGETS_HEADER_2025, TARGETS_ROWS_2025)
    load_row(row)

    # The 2025 file is corrected: one line removed. Saved again under the same name.
    make_workbook("sales/targets", "Sales_Targets_2025.xlsx", "Targets", TARGETS_HEADER_2025, TARGETS_ROWS_2025[:2],
                  minute=10)
    load_row(row)

    assert tag_counts(catalog, "file_sales_targets") == {"2025": 2}


def test_two_years_are_kept_side_by_side(nb, catalog, make_workbook, load_row, row_for):
    row = row_for("sales_targets")
    # Step 1: the 2025 file arrives and loads.
    make_workbook("sales/targets", "Sales_Targets_2025.xlsx", "Targets", TARGETS_HEADER_2025, TARGETS_ROWS_2025,
                  minute=1)
    load_row(row)
    # Step 2: the 2026 file arrives later (newest), with an extra column, and loads.
    make_workbook("sales/targets", "Sales_Targets_2026.xlsx", "Targets", TARGETS_HEADER_2026, TARGETS_ROWS_2026,
                  minute=20)
    result = load_row(row)

    assert result["file_name"] == "Sales_Targets_2026.xlsx"
    assert tag_counts(catalog, "file_sales_targets") == {"2025": 3, "2026": 2}
    # The new column exists; the older year has no value there.
    channels = {(r["_source_tag"], r["Channel"]) for r in catalog.rows("file_sales_targets")}
    assert channels == {("2025", None), ("2026", "Retail"), ("2026", "Online")}


def test_full_replaces_everything(nb, catalog, make_workbook, load_row, row_for):
    row = row_for("price_list")
    # Step 1: October price list.
    make_workbook("sales/prices", "Price_List_2026-10.xlsx", "Prices", PRICE_HEADER,
                  [["000000000000400100", "EUR", 12.5], ["000000000000400200", "EUR", 7],
                   ["000000000000400300", "USD", 3.2]],
                  title_lines=PRICE_TITLE, minute=1)
    load_row(row)
    # Step 2: November price list, newest, fewer lines.
    make_workbook("sales/prices", "Price_List_2026-11.xlsx", "Prices", PRICE_HEADER,
                  [["000000000000400100", "EUR", 13], ["000000000000400200", "EUR", 7.4]],
                  title_lines=PRICE_TITLE, minute=30)
    load_row(row)

    rows = catalog.rows("file_price_list")
    assert tag_counts(catalog, "file_price_list") == {"Price_List_2026-11": 2}
    assert sorted(r["Price"] for r in rows) == ["13", "7.4"]


def test_unknown_load_mode_fails_and_writes_nothing(nb, catalog, make_workbook, load_row, row_for):
    make_workbook("sales/targets", "Sales_Targets_2025.xlsx", "Targets", TARGETS_HEADER_2025, TARGETS_ROWS_2025)
    row = row_for("sales_targets")
    row["load_mode"] = "APPEND"

    result = load_row(row)

    assert result["status"] == "failed"
    assert "Unknown load mode 'APPEND'" in result["error"]
    assert catalog.get("file_sales_targets").exists() is False


def test_write_action_for_each_mode(nb):
    replace = nb.build_write_action("REPLACE", "FY2026")
    full = nb.build_write_action("FULL", "Price_List")
    quoted = nb.build_write_action("REPLACE", "Plan_O'Neil")

    assert replace == {"mode": "REPLACE", "delete_condition": "_source_tag = 'FY2026'"}
    assert full == {"mode": "FULL", "delete_condition": None}
    assert quoted["delete_condition"] == "_source_tag = 'Plan_O''Neil'"
