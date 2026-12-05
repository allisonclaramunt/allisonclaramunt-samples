"""The TMDL reader: tables, columns, measures with quoted names, hierarchies and the column behind each level."""


def test_every_table_of_the_model_is_read(model):
    assert sorted(model) == ["dim_date", "dim_material", "dim_plant", "dim_work_centre", "fact_production"]


def test_columns_and_measures_are_kept_apart(model):
    fact = model["fact_production"]
    assert "order_number" in fact["columns"]
    assert "Confirmed Quantity" in fact["measures"]
    assert "Confirmed Quantity" not in fact["columns"]
    assert fact["measures"] == {"Confirmed Quantity", "Scrap Quantity", "Planned Quantity",
                                "Scrap %", "Yield %", "Plan Attainment %"}


def test_hierarchy_levels_know_their_column(model):
    assert model["dim_date"]["hierarchies"] == {"Calendar": {"Year": "year", "Month": "month_name", "Week": "iso_week"}}


def test_a_level_column_line_is_not_read_as_a_table_column(model):
    # "\t\t\tcolumn: year" belongs to a level; the table columns are the "\tcolumn" lines only
    assert model["dim_date"]["columns"] == {"date", "year", "month_number", "month_name", "iso_week", "year_month"}


def test_quoted_names_lose_their_quotes(tmdl):
    assert tmdl.unquote_name("'Scrap %'") == "Scrap %"
    assert tmdl.unquote_name("'Plant''s name'") == "Plant's name"
    assert tmdl.unquote_name("year") == "year"


def test_one_table_file_on_its_own(tmdl):
    text = "table 'Fact Sales'\n\tmeasure 'Net Sales' = SUM ( x[y] )\n\tcolumn amount\n\t\tdataType: decimal\n"
    name, table = tmdl.read_table_file(text)
    assert name == "Fact Sales"
    assert table["measures"] == {"Net Sales"}
    assert table["columns"] == {"amount"}
