"""A whole load group, as pl_load_files runs it: one bad file fails alone, and a new file is only config."""

import json

FORECAST_HEADER = ["Fiscal Year", "Quarter", "Cost Center", "Amount"]
FORECAST_ROWS = [["FY2026", "Q1", "0000100023", 400], ["FY2026", "Q1", "0000100024", 310]]
BUDGET_HEADER = ["Fiscal Year", "Cost Center", "Amount"]
BUDGET_ROWS = [["FY2026", "0000100023", 1250], ["FY2026", "0000100024", 980]]
TARGETS_HEADER = ["Year", "Sales Org", "Material", "Target Qty"]
TARGETS_ROWS = [[2026, "1000", "000000000000400100", 130]]
PRICE_HEADER = ["Material", "Currency", "Price"]
PRICE_ROWS = [["000000000000400100", "EUR", 12.5]]


def statuses(results):
    """file_key -> status. Example: {"budget": "loaded", "forecast": "failed"}."""
    return {result["file_key"]: result["status"] for result in results}


def test_bad_file_fails_while_the_others_load(nb, catalog, make_workbook, registry_rows, run_load_group):
    # Budget is fine. The forecast workbook was saved with a renamed sheet.
    make_workbook("planning/budget", "FY2026_Budget.xlsx", "Budget", BUDGET_HEADER, BUDGET_ROWS)
    make_workbook("planning/forecast", "FY2026_Forecast_Q1.xlsx", "Forecast v2", FORECAST_HEADER, FORECAST_ROWS)

    results = run_load_group(registry_rows, "planning")

    assert statuses(results) == {"budget": "loaded", "forecast": "failed"}
    failed = [r for r in results if r["status"] == "failed"][0]
    assert failed["file_name"] == "FY2026_Forecast_Q1.xlsx"
    assert "Forecast" in failed["error"] and "not found" in failed["error"]
    # The good file is in Bronze; the bad one wrote nothing.
    assert len(catalog.rows("file_budget")) == 2
    assert catalog.get("file_forecast").exists() is False


def test_missing_file_fails_while_the_others_load(nb, catalog, make_workbook, registry_rows, run_load_group):
    # Targets are there; the price list folder only holds a file that matches no pattern.
    make_workbook("sales/targets", "Sales_Targets_2026.xlsx", "Targets", TARGETS_HEADER, TARGETS_ROWS)
    make_workbook("sales/prices", "Prices_draft.xlsx", "Prices", PRICE_HEADER, PRICE_ROWS)

    results = run_load_group(registry_rows, "sales")

    assert statuses(results) == {"sales_targets": "loaded", "price_list": "failed"}
    failed = [r for r in results if r["status"] == "failed"][0]
    assert failed["error"].startswith("FileNotFoundError: No file matches")
    assert len(catalog.rows("file_sales_targets")) == 1


def test_results_are_json_for_the_pipeline(nb, make_workbook, registry_rows, run_load_group):
    make_workbook("planning/budget", "FY2026_Budget.xlsx", "Budget", BUDGET_HEADER, BUDGET_ROWS)
    make_workbook("planning/forecast", "FY2026_Forecast_Q1.xlsx", "Forecast", FORECAST_HEADER, FORECAST_ROWS)

    results = run_load_group(registry_rows, "planning")
    parsed = [json.loads(nb.result_to_json(result)) for result in results]

    assert parsed[0] == {
        "status": "loaded", "file_key": "budget", "file_name": "FY2026_Budget.xlsx", "source_tag": "FY2026",
        "target_table": "file_budget", "load_mode": "REPLACE", "rows": 2, "error": None,
    }
    assert parsed[1]["source_tag"] == "FY2026_Q1"


def test_a_new_file_is_only_a_new_config_row(nb, catalog, make_workbook, registry_rows, run_load_group):
    # Step 1: the business delivers a new workbook.
    make_workbook("sales/freight", "Freight_Rates_2026.xlsx", "Rates",
                  ["Lane", "Incoterm", "Rate per Pallet"], [["PL01-PL02", "FCA", 85], ["PL01-PL03", "FCA", 120]])
    make_workbook("sales/targets", "Sales_Targets_2026.xlsx", "Targets", TARGETS_HEADER, TARGETS_ROWS)
    make_workbook("sales/prices", "Price_List_2026-11.xlsx", "Prices", PRICE_HEADER, PRICE_ROWS,
                  title_lines=[["Price list"], [""]])

    # Step 2: one new row, the same values as sql/06_register_new_file_example.sql. No code changes.
    registry_rows.append({
        "load_group": "sales", "file_id": 6, "file_key": "freight_rates", "folder_path": "sales/freight",
        "file_name_pattern": r"^Freight_Rates_\d{4}\.xlsx$", "sheet_name": "Rates", "header_row": 1,
        "target_table": "file_freight_rates", "load_mode": "REPLACE", "source_tag_rule": r"_(\d{4})\.xlsx$",
    })
    results = run_load_group(registry_rows, "sales")

    # Step 3: the new file loads with the rest of its group.
    assert statuses(results) == {"sales_targets": "loaded", "price_list": "loaded", "freight_rates": "loaded"}
    rows = catalog.rows("file_freight_rates")
    assert [r["Lane"] for r in rows] == ["PL01-PL02", "PL01-PL03"]
    assert {r["Rate_per_Pallet"] for r in rows} == {"85", "120"}
    assert {r["_source_tag"] for r in rows} == {"2026"}


def test_seed_sql_matches_registry(registry_rows, seed_sql):
    """The test registry and the seed script describe the same files."""
    seed = seed_sql
    for row in registry_rows:
        assert "N'" + row["file_key"] + "'" in seed
        assert "N'" + row["file_name_pattern"] + "'" in seed
        assert "N'" + row["target_table"] + "'" in seed
        assert "'" + row["load_mode"] + "'" in seed
