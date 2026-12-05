"""The PBIR reader: pages in tab order, visuals, bookmarks, button links and the fields inside a visual."""

from pathlib import Path

MODEL = Path(__file__).resolve().parents[1] / "fabric" / "sm_plant_output.SemanticModel"


def test_pages_come_in_tab_order(clean_report):
    assert [page["name"] for page in clean_report["pages"]] == ["home", "output_overview", "scrap_analysis", "plan_vs_actual"]
    assert all(page["in_tabs"] and not page["hidden"] for page in clean_report["pages"])


def test_visuals_are_read_per_page(clean_report):
    counts = {page["name"]: len(page["visuals"]) for page in clean_report["pages"]}
    assert counts == {"home": 5, "output_overview": 7, "scrap_analysis": 5, "plan_vs_actual": 7}


def test_the_model_is_found_through_definition_pbir(clean_report, defects_report):
    assert clean_report["model_dir"].resolve() == MODEL.resolve()
    assert defects_report["model_dir"].resolve() == MODEL.resolve()


def test_bookmarks_and_the_page_each_opens(clean_report):
    assert clean_report["bookmarks"] == {"bm_plan_current_year": "plan_vs_actual", "bm_scrap_pl01": "scrap_analysis"}
    assert clean_report["bookmarks_listed"] == ["bm_scrap_pl01", "bm_plan_current_year"]


def visual(report, page, name):
    for item in next(p for p in report["pages"] if p["name"] == page)["visuals"]:
        if item["name"] == name:
            return item
    raise KeyError(name)


def test_button_links(pbir, clean_report):
    assert pbir.button_link(visual(clean_report, "home", "btn_scrap_analysis")) == ("PageNavigation", "scrap_analysis")
    assert pbir.button_link(visual(clean_report, "home", "btn_scrap_pl01")) == ("Bookmark", "bm_scrap_pl01")
    assert pbir.button_link(visual(clean_report, "home", "txt_title")) == (None, None)


def test_fields_come_from_projections_sorts_filters_and_saved_levels(pbir, clean_report):
    table = visual(clean_report, "scrap_analysis", "table_scrap_orders")
    refs = pbir.field_refs(table["json"])
    assert ("fact_production", "Column", "order_number") in refs
    assert ("fact_production", "Measure", "Scrap Quantity") in refs  # in the values and in the filter's field
    matrix = visual(clean_report, "plan_vs_actual", "matrix_plan_by_calendar")
    refs = pbir.field_refs(matrix["json"])
    assert ("dim_date", "HierarchyLevel", "Calendar.Week") in refs
    assert ("dim_date", "Column", "iso_week") in refs  # the identity key of the saved Week level


def test_a_reference_through_a_query_alias_is_not_a_model_field(pbir):
    node = {"Measure": {"Expression": {"SourceRef": {"Source": "f"}}, "Property": "Scrap Quantity"}}
    assert pbir.field_refs(node) == []


def test_literal_text_strips_the_quotes(pbir):
    assert pbir.literal_text({"expr": {"Literal": {"Value": "'home'"}}}) == "home"
    assert pbir.literal_text({"expr": {"Literal": {"Value": "true"}}}) == "true"
