"""The click-through test plan: tabs, buttons, matrix levels and every slicer alone, in pairs and all together."""

import csv


def test_plan_size_of_the_clean_report(fe, clean_report):
    counts = fe.count_cases(fe.build_test_plan(clean_report))
    assert dict(counts) == {"tab": 4, "button": 8, "matrix_level": 5, "slicer_alone": 9, "slicer_several": 9,
                            "slicer_pair": 10, "slicers_all": 2}


def test_slicer_cases_per_page_follow_n_n_pairs_and_all(fe, clean_report):
    pages = fe.slicers_by_page(clean_report)
    assert {page: len(names) for page, names in pages.items()} == {"output_overview": 3, "scrap_analysis": 2, "plan_vs_actual": 4}
    plan = fe.slicer_cases(clean_report)
    for page, names in pages.items():
        n = len(names)
        kinds = [item["kind"] for item in plan if item["page"] == page]
        assert kinds.count("slicer_alone") == n
        assert kinds.count("slicer_several") == n
        assert kinds.count("slicer_pair") == n * (n - 1) // 2
        assert kinds.count("slicers_all") == (1 if n >= 3 else 0)


def test_the_pairs_of_one_page(fe, clean_report):
    pairs = [item["item"] for item in fe.slicer_cases(clean_report)
             if item["kind"] == "slicer_pair" and item["page"] == "output_overview"]
    assert pairs == ["slc_plant + slc_year", "slc_plant + slc_work_centre_group", "slc_year + slc_work_centre_group"]


def test_all_slicers_together_lists_every_slicer_of_the_page(fe, clean_report):
    together = [item for item in fe.slicer_cases(clean_report) if item["kind"] == "slicers_all"]
    assert [(item["page"], item["item"]) for item in together] == [
        ("output_overview", "slc_plant + slc_year + slc_work_centre_group"),
        ("plan_vs_actual", "slc_plant + slc_year + slc_work_centre + slc_material"),
    ]


def test_one_level_case_per_row_below_the_top(fe, clean_report):
    levels = [(item["item"], item["action"]) for item in fe.matrix_level_cases(clean_report)]
    assert len(levels) == 5
    assert levels[2] == ("matrix_plan_by_calendar",
                         "open one dim_date[Calendar.Year] row with +: its dim_date[Calendar.Month] rows show data")


def test_every_button_is_one_click(fe, clean_report):
    buttons = [(item["page"], item["item"]) for item in fe.button_cases(clean_report)]
    assert ("home", "btn_scrap_pl01") in buttons
    assert buttons.count(("plan_vs_actual", "btn_home")) == 1
    assert len(buttons) == 8


def test_the_defects_report_still_gets_a_plan(fe, defects_report):
    counts = fe.count_cases(fe.build_test_plan(defects_report))
    assert counts["tab"] == 5  # the empty tab is still a tab to open: it is where a user would see the problem
    assert counts["button"] == 9


def test_distinct_fields_used(fe, clean_report):
    # 16 fields in the visuals' roles, 3 hierarchy levels, and the iso_week identity key of a saved level
    assert fe.count_fields(clean_report) == 20


def test_the_plan_as_a_csv_checklist(fe, clean_report, tmp_path):
    path = tmp_path / "plan.csv"
    fe.write_plan_csv(fe.build_test_plan(clean_report), str(path))
    with open(str(path), newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 47
    assert rows[0] == {"number": "1", "kind": "tab", "page": "home", "item": "",
                       "action": "open the tab; every visual shows data or a clear empty state", "result": ""}
    assert rows[-1]["kind"] == "slicers_all"
