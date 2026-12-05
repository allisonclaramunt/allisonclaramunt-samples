"""The band table built in Gold: no gap, no overlap, every value in exactly one band, wrong definitions refused."""

import pytest

from conftest import number_or_none, price_change_fraction


def test_the_table_has_both_groups_in_slicer_order(bands_nb, band_rows):
    assert [row["band_group"] for row in band_rows].count(bands_nb.VALUE_GROUP) == 6
    assert [row["band_group"] for row in band_rows].count(bands_nb.PRICE_GROUP) == 7
    for group in bands_nb.band_groups(band_rows):
        sorts = [row["band_sort"] for row in band_rows if row["band_group"] == group]
        assert sorts == sorted(sorts)
    assert set(band_rows[0]) == set(bands_nb.COLUMNS)


def test_the_defined_bands_have_no_problem(bands_nb):
    rows = bands_nb.definitions_as_rows(bands_nb.BAND_DEFINITIONS)
    assert bands_nb.band_problems(rows) == []


def sweep_values():
    """Many values, from far below the lowest limit to far above the highest, every limit and its neighbours."""
    limits = [2500.0, 250.0, -250.0, -2500.0, 0.2, 0.05, -0.05, -0.2]
    values = [0.0, 1e-9, -1e-9, 1e9, -1e9]
    for limit in limits:
        values += [limit, limit + 0.001, limit - 0.001, limit * 10, limit / 10]
    values += [step / 7.0 for step in range(-30000, 30001, 37)]
    return values


@pytest.mark.parametrize("group", ["Stock value change", "Moving price change"])
def test_every_value_falls_in_exactly_one_band(bands_nb, band_rows, group):
    group_rows = bands_nb.rows_of_group(band_rows, group)
    for value in sweep_values():
        assert len(bands_nb.bands_of_value(group_rows, value)) == 1, value


def test_limits_lower_included_upper_excluded(bands_nb, band_rows):
    value_rows = bands_nb.rows_of_group(band_rows, bands_nb.VALUE_GROUP)
    assert bands_nb.bands_of_value(value_rows, 2500.0) == ["Increase 2,500 EUR or more"]
    assert bands_nb.bands_of_value(value_rows, 2499.99) == ["Increase 250 to 2,500 EUR"]
    assert bands_nb.bands_of_value(value_rows, -250.0) == ["Small change (under 250 EUR)"]
    assert bands_nb.bands_of_value(value_rows, -2500.0) == ["Decrease 250 to 2,500 EUR"]
    assert bands_nb.bands_of_value(value_rows, -2500.01) == ["Decrease 2,500 EUR or more"]


def test_zero_and_blank_have_their_own_bands(bands_nb, band_rows):
    value_rows = bands_nb.rows_of_group(band_rows, bands_nb.VALUE_GROUP)
    price_rows = bands_nb.rows_of_group(band_rows, bands_nb.PRICE_GROUP)
    assert bands_nb.bands_of_value(value_rows, 0.0) == ["No change"]
    assert bands_nb.bands_of_value(price_rows, 0.0) == ["No change"]
    assert bands_nb.bands_of_value(price_rows, None) == ["No price on one of the days"]
    # The stock value change is never blank, so its group has no blank band
    assert bands_nb.bands_of_value(value_rows, None) == []


def test_every_fake_stock_row_lands_in_one_band_per_group(bands_nb, band_rows, stock_changes):
    value_rows = bands_nb.rows_of_group(band_rows, bands_nb.VALUE_GROUP)
    price_rows = bands_nb.rows_of_group(band_rows, bands_nb.PRICE_GROUP)
    landed = {}
    for row in stock_changes:
        value_band = bands_nb.bands_of_value(value_rows, float(row["value_change_eur"]))
        change = price_change_fraction(number_or_none(row["price_start"]), number_or_none(row["price_end"]))
        price_band = bands_nb.bands_of_value(price_rows, change)
        assert len(value_band) == 1 and len(price_band) == 1, row
        landed[(row["material"], row["plant"])] = (value_band[0], price_band[0])
    # A few rows checked by hand
    assert landed[("000000000000100234", "PL02")] == ("No change", "No price on one of the days")
    assert landed[("000000000000100235", "PL02")] == ("Small change (under 250 EUR)", "Within 5 % up or down")
    assert landed[("000000000000100236", "PL01")] == ("Decrease 250 to 2,500 EUR", "Down 5 to 20 %")
    assert landed[("000000000000100237", "PL02")] == ("Decrease 2,500 EUR or more", "No price on one of the days")
    assert landed[("000000000000100238", "PL02")] == ("Small change (under 250 EUR)", "Up 20 % or more")
    assert landed[("000000000000100239", "PL01")][1] == "Within 5 % up or down"


def changed_definitions(bands_nb, band_name, lower, upper):
    """The definitions with one band's limits replaced."""
    result = []
    for definition in bands_nb.BAND_DEFINITIONS:
        if definition[2] == band_name:
            definition = (definition[0], definition[1], definition[2], lower, upper, definition[5])
        result.append(definition)
    return result


def test_a_gap_is_refused(bands_nb):
    definitions = changed_definitions(bands_nb, "Increase 250 to 2,500 EUR", 300.0, 2500.0)
    with pytest.raises(ValueError) as error:
        bands_nb.build_band_table(definitions)
    assert "gap between 250.0 and 300.0" in str(error.value)


def test_an_overlap_is_refused(bands_nb):
    definitions = changed_definitions(bands_nb, "Up 5 to 20 %", 0.04, 0.20)
    with pytest.raises(ValueError) as error:
        bands_nb.build_band_table(definitions)
    assert "overlap" in str(error.value)


def test_an_open_end_that_is_closed_is_refused(bands_nb):
    definitions = changed_definitions(bands_nb, "Increase 2,500 EUR or more", 2500.0, 100000.0)
    with pytest.raises(ValueError) as error:
        bands_nb.build_band_table(definitions)
    assert "values from 100000.0 up are in no band" in str(error.value)


def test_a_missing_zero_band_is_refused(bands_nb):
    definitions = [d for d in bands_nb.BAND_DEFINITIONS if not (d[0] == bands_nb.VALUE_GROUP and d[5] == "zero")]
    with pytest.raises(ValueError) as error:
        bands_nb.build_band_table(definitions)
    assert "needs exactly one zero band" in str(error.value)


def test_a_zero_band_with_limits_is_refused(bands_nb):
    definitions = list(bands_nb.BAND_DEFINITIONS) + [(bands_nb.PRICE_GROUP, 8, "Almost no change", -0.001, 0.001, "zero")]
    with pytest.raises(ValueError) as error:
        bands_nb.build_band_table(definitions)
    message = str(error.value)
    assert "must have no limits" in message
    assert "needs exactly one zero band" in message
