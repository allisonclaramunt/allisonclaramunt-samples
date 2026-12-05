"""The semantic model in TMDL: every slow measure has its fast twin, and the fast twins use the fast patterns."""

import re

from conftest import MODEL

MEASURE = re.compile(r"^\tmeasure '([^']+)' =(.*)$")
PROPERTY = re.compile(r"^\t\t[a-zA-Z]+(:|$)")


def measures(table):
    """{measure name: DAX text} of one TMDL table file (properties and descriptions left out)."""
    found, name, body = {}, None, []
    for line in (MODEL / "tables" / (table + ".tmdl")).read_text(encoding="utf-8").splitlines():
        match = MEASURE.match(line)
        if match:
            if name:
                found[name] = "\n".join(body)
            name, body = match.group(1), [match.group(2)]
            continue
        if name and (line.startswith("\t\t\t") or line.strip() == ""):
            body.append(line)
        elif name and (PROPERTY.match(line) or line.startswith("\t")):
            found[name] = "\n".join(body)
            name, body = None, []
    if name:
        found[name] = "\n".join(body)
    return found


def compact(dax):
    """DAX without spaces, to search for a pattern whatever the layout."""
    return re.sub(r"\s+", "", dax)


INVENTORY = measures("fact_inventory_position")
ORDERS = measures("fact_sales_order_line")
ALL = dict(INVENTORY, **ORDERS)


def test_every_slow_measure_has_a_fast_twin():
    slow = [name for name in ALL if name.endswith(" (before)")]
    assert len(slow) == 7
    for name in slow:
        assert name.replace(" (before)", "") in ALL, name


def test_fast_measures_never_call_slow_ones():
    for name, dax in ALL.items():
        if not name.endswith(" (before)"):
            assert "(before)]" not in dax, name


def test_unit_measures_group_the_fact_instead_of_filtering_by_it():
    for name in ("Order Unit", "Order Value per Unit"):
        fast, slow = compact(ORDERS[name]), compact(ORDERS[name + " (before)"])
        assert "SUMMARIZE(fact_sales_order_line,dim_unit_of_measure[unit_code])" in fast
        assert "CALCULATETABLE(" not in fast
        assert "CALCULATETABLE(VALUES(dim_unit_of_measure[unit_code]),fact_sales_order_line)" in slow


def test_band_filters_skip_combinations_without_inventory():
    for name in ("Value Change In Selected Bands", "Price Change In Selected Bands"):
        fast, slow = compact(INVENTORY[name]), compact(INVENTORY[name + " (before)"])
        assert fast.startswith("IF(NOTISEMPTY(fact_inventory_position),IF(NOTISFILTERED(")
        assert "ISEMPTY(fact_inventory_position)" not in slow


def test_price_measures_test_the_price_before_the_expensive_check():
    for name in ("Moving Price Local", "Moving Price Local Start", "Moving Price Change %"):
        fast = compact(INVENTORY[name])
        assert "LASTNONBLANK" not in fast
        assert re.search(r"IF\(Price\w*>0(&&Price\w*>0)?,IF\(\[OneMaterialInOnePlant\]", fast), name
    assert "LASTNONBLANK" in compact(INVENTORY["Moving Price Local (before)"])


def test_snapshot_days_ignore_material_and_plant():
    for name in ("Last Snapshot Day", "First Snapshot Day"):
        dax = compact(INVENTORY[name])
        assert "REMOVEFILTERS(dim_material)" in dax and "REMOVEFILTERS(dim_plant)" in dax


def test_band_tables_have_no_relationship():
    relationships = (MODEL / "relationships.tmdl").read_text(encoding="utf-8")
    assert "change_band" not in relationships
