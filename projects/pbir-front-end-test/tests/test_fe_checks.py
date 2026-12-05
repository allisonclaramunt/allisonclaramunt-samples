"""The static checks: the clean report passes, and every planted defect is found where it was planted."""

import json


def found(findings):
    """(check, page, visual) of every finding, the way the tests compare them."""
    return sorted((item["check"], item["page"], item["visual"]) for item in findings)


def test_the_clean_report_has_no_findings(fe, clean_report, model):
    assert fe.run_checks(clean_report, model) == []


def test_every_planted_defect_is_found_and_nothing_else(fe, defects_report, model):
    assert found(fe.run_checks(defects_report, model)) == sorted([
        ("field", "scrap_analysis", "matrix_scrap_by_material"),
        ("field", "scrap_analysis", "table_scrap_orders"),
        ("matrix", "output_overview", "matrix_output_by_work_centre"),
        ("level_key", "scrap_analysis", "matrix_scrap_by_material"),
        ("level_key", "plan_vs_actual", "matrix_plan_by_calendar"),
        ("button", "home", "btn_material_overview"),
        ("button", "plan_vs_actual", "btn_current_year"),
        ("bookmark", "", "bm_scrap_pl01"),
        ("tab", "page_1", ""),
    ])


def messages(fe, report, model, check):
    return [item["message"] for item in fe.run_checks(report, model) if item["check"] == check]


def test_field_messages_name_the_kind_and_the_field(fe, defects_report, model):
    assert messages(fe, defects_report, model, "field") == [
        "measure fact_production[Scrap Rate %] is not in the model",
        "column fact_production[scrap_reason] is not in the model",  # used only by a visual-level filter
    ]


def test_level_key_messages_say_what_is_wrong(fe, defects_report, model):
    assert messages(fe, defects_report, model, "level_key") == [
        "saved level 1 (dim_material[product_group]) is keyed to dim_material[material], expected dim_material[product_group]",
        "saved level 3 (dim_date[Calendar.Week]) has no identity key: opening a row fails",
    ]


def test_navigation_messages_name_the_missing_target(fe, defects_report, model):
    assert messages(fe, defects_report, model, "button") == [
        "opens page 'material_overview', which does not exist",
        "applies bookmark 'bm_plan_last_year', which does not exist",
    ]
    assert messages(fe, defects_report, model, "bookmark") == ["opens page 'scrap_by_plant', which does not exist"]
    assert messages(fe, defects_report, model, "tab") == ["the tab 'Page 1' is an empty page"]


def test_a_row_added_on_top_shifts_every_saved_level(fe, pbir, model, report_copy, change_visual):
    # The drift seen in real reports: a new row field goes first, the saved levels stay where they were
    def add_plant_row_on_top(data):
        rows = data["visual"]["query"]["queryState"]["Rows"]["projections"]
        rows.insert(0, {"field": {"Column": {"Expression": {"SourceRef": {"Entity": "dim_plant"}}, "Property": "plant_name"}},
                        "queryRef": "dim_plant.plant_name", "nativeQueryRef": "plant_name"})
    change_visual(report_copy, "scrap_analysis", "matrix_scrap_by_material", add_plant_row_on_top)
    problems = messages(fe, pbir.read_report(report_copy), model, "level_key")
    assert problems == ["saved level 1 (dim_plant[plant_name]) is keyed to dim_material[product_group], "
                        "expected dim_plant[plant_name]"]


def test_more_saved_levels_than_rows(fe, pbir, model, report_copy, change_visual):
    def drop_last_row(data):
        data["visual"]["query"]["queryState"]["Rows"]["projections"] = []
    change_visual(report_copy, "scrap_analysis", "matrix_scrap_by_material", drop_last_row)
    report = pbir.read_report(report_copy)
    assert messages(fe, report, model, "level_key") == ["saved level 1 has no row field at its position"]
    assert messages(fe, report, model, "matrix") == ["the matrix has no Rows bound"]


def test_a_matrix_without_saved_levels_passes(fe, pbir, model, report_copy, change_visual):
    def forget_saved_state(data):
        del data["visual"]["expansionStates"]
    change_visual(report_copy, "plan_vs_actual", "matrix_plan_by_calendar", forget_saved_state)
    assert fe.run_checks(pbir.read_report(report_copy), model) == []


def test_a_hierarchy_level_missing_from_the_model(fe, model):
    assert fe.field_exists(("dim_date", "HierarchyLevel", "Calendar.Week"), model)
    assert not fe.field_exists(("dim_date", "HierarchyLevel", "Calendar.Day"), model)
    assert not fe.field_exists(("dim_date", "HierarchyLevel", "Fiscal.Year"), model)
    assert not fe.field_exists(("dim_customer", "Column", "customer"), model)


def test_bookmarks_json_and_the_bookmark_files_must_agree(fe, pbir, model, report_copy):
    listing = report_copy / "definition" / "bookmarks" / "bookmarks.json"
    data = json.loads(listing.read_text(encoding="utf-8"))
    data["items"] = [{"name": "bm_scrap_pl01"}, {"name": "bm_old_view"}]
    listing.write_text(json.dumps(data), encoding="utf-8")
    assert messages(fe, pbir.read_report(report_copy), model, "bookmark") == [
        "has a file but is not listed in bookmarks.json",
        "is listed in bookmarks.json but has no file",
    ]


def test_tabs_and_page_folders_must_agree(fe, pbir, model, report_copy):
    pages = report_copy / "definition" / "pages" / "pages.json"
    data = json.loads(pages.read_text(encoding="utf-8"))
    data["pageOrder"] = ["home", "output_overview", "scrap_analysis", "old_page"]
    pages.write_text(json.dumps(data), encoding="utf-8")
    report = pbir.read_report(report_copy)
    assert found([item for item in fe.run_checks(report, model) if item["check"] == "tab"]) == [
        ("tab", "old_page", ""), ("tab", "plan_vs_actual", "")]


def test_a_hidden_empty_page_is_not_a_tab_problem(fe, pbir, model, report_copy):
    page = report_copy / "definition" / "pages" / "notes"
    page.mkdir()
    (page / "page.json").write_text(json.dumps({"name": "notes", "displayName": "Notes", "visibility": "HiddenInViewMode"}),
                                    encoding="utf-8")
    pages = report_copy / "definition" / "pages" / "pages.json"
    data = json.loads(pages.read_text(encoding="utf-8"))
    data["pageOrder"].append("notes")
    pages.write_text(json.dumps(data), encoding="utf-8")
    assert fe.run_checks(pbir.read_report(report_copy), model) == []
