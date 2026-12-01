"""Which file is loaded, and which source tag it gets. Plain Python: no Spark needed."""

import pytest

BUDGET_PATTERN = r"^FY\d{4}_Budget\.xlsx$"


def entry(name, minute):
    """A folder entry like the notebook's listing returns."""
    return {"name": name, "path": "/files/planning/budget/" + name, "modified": minute * 60000}


def test_newest_matching_file_is_picked_and_others_ignored(nb):
    entries = [
        entry("FY2025_Budget.xlsx", 1),
        entry("FY2026_Budget.xlsx", 5),
        entry("FY2026_Budget_copy.xlsx", 9),   # newer, but not the registered name
        entry("Budget_notes.txt", 9),          # not Excel
        entry("Readme_Budget.xlsx", 9),        # Excel, matches no pattern
    ]

    picked = nb.pick_newest_match(entries, BUDGET_PATTERN)

    assert picked["name"] == "FY2026_Budget.xlsx"


def test_older_year_is_picked_when_it_was_saved_last(nb):
    entries = [entry("FY2026_Budget.xlsx", 5), entry("FY2025_Budget.xlsx", 7)]

    picked = nb.pick_newest_match(entries, BUDGET_PATTERN)

    assert picked["name"] == "FY2025_Budget.xlsx"


def test_excel_lock_file_is_never_picked(nb):
    # A loose pattern that the lock file would match by name.
    entries = [entry("FY2026_Budget.xlsx", 5), entry("~$FY2026_Budget.xlsx", 8)]

    picked = nb.pick_newest_match(entries, r"Budget\.xlsx$")

    assert picked["name"] == "FY2026_Budget.xlsx"


def test_matching_ignores_case(nb):
    entries = [entry("fy2026_budget.XLSX", 5)]

    assert nb.pick_newest_match(entries, BUDGET_PATTERN)["name"] == "fy2026_budget.XLSX"


def test_no_matching_file_raises(nb):
    entries = [entry("Readme_Budget.xlsx", 1), entry("FY2026_Budget_copy.xlsx", 2)]

    with pytest.raises(FileNotFoundError, match="No file matches"):
        nb.pick_newest_match(entries, BUDGET_PATTERN)


def test_empty_folder_raises(nb):
    with pytest.raises(FileNotFoundError):
        nb.pick_newest_match([], BUDGET_PATTERN)


@pytest.mark.parametrize(
    "file_name, rule, expected",
    [
        ("FY2026_Budget.xlsx", r"^(FY\d{4})_", "FY2026"),
        ("FY2026_Forecast_Q2.xlsx", r"^(FY\d{4})_Forecast_(Q[1-4])", "FY2026_Q2"),
        ("Sales_Targets_2025.xlsx", r"_(\d{4})\.xlsx$", "2025"),
        ("Price_List_2026-11.xlsx", "", "Price_List_2026-11"),
    ],
)
def test_source_tag_from_rule(nb, file_name, rule, expected):
    assert nb.derive_source_tag(file_name, rule) == expected


def test_source_tag_rule_that_captures_nothing_fails(nb):
    with pytest.raises(ValueError, match="does not capture"):
        nb.derive_source_tag("Budget_final.xlsx", r"^(FY\d{4})_")


def test_join_folder_handles_slashes(nb):
    assert nb.join_folder("Files/business_files/", "/planning/budget") == "Files/business_files/planning/budget"
