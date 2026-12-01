"""parity.py: the planted difference is found, and nothing else: format, order and surrogate keys do not count."""

from decimal import Decimal

import pytest

from mig_paths import DATA  # also puts migration/ on sys.path

import parity  # noqa: E402

OLD, NEW = DATA / "parity" / "old", DATA / "parity" / "new"


@pytest.fixture(scope="module")
def reports():
    return parity.compare_folders(OLD, NEW)


def test_both_tables_are_compared(reports):
    assert sorted(reports) == ["dim_customer", "fact_sales"]


def test_the_planted_difference_is_the_only_one(reports):
    report = reports["fact_sales"]
    assert report["differences"] == [{
        "kind": "value_changed", "key": "4500000107|000020", "column": "net_value", "old": "1250.0000", "new": "1205.00",
    }]
    assert report["tolerated"] == []
    assert report["row_count_old"] == report["row_count_new"] == 12
    assert report["checksum_old"] != report["checksum_new"]


def test_the_sum_check_points_to_the_same_customer(reports):
    assert reports["fact_sales"]["sum_mismatches"] == [
        {"group": "0000100023", "column": "net_value", "old": "3144.2900", "new": "3099.29"},
    ]


def test_format_order_and_surrogate_keys_do_not_count(reports):
    # The files differ as text: other row order, 84.3000 vs 84.3, new keys, other load-time format, a trailing blank
    assert (OLD / "dim_customer.csv").read_text(encoding="utf-8") != (NEW / "dim_customer.csv").read_text(encoding="utf-8")
    report = reports["dim_customer"]
    assert parity.is_clean(report)
    assert report["checksum_old"] == report["checksum_new"]
    assert not parity.is_clean(reports["fact_sales"])


@pytest.mark.parametrize("value, expected", [
    ("84.3000", "84.3"), ("5.000", "5"), ("0.00", "0"), (" Contoso ", "Contoso"), (None, ""),
    ("0000100023", "0000100023"), ("000010", "000010"),
    ("2026-10-03 00:00:00.000", "2026-10-03"), ("2026-10-03T08:15:00", "2026-10-03 08:15:00"),
])
def test_normalize_value(value, expected):
    assert parity.normalize_value(value) == expected


def test_each_kind_of_difference_is_classified():
    spec = {"keys": ["id"], "numeric": ["amount"], "group_by": None, "ignore": []}
    old = [{"id": "1", "amount": "10.00"}, {"id": "2", "amount": "20.00"}, {"id": "3", "amount": "30.00"}]
    new = [{"id": "1", "amount": "10.004"}, {"id": "2", "amount": "21.00"}, {"id": "4", "amount": "40.00"}]
    report = parity.compare_tables(old, new, spec)
    kinds = sorted((d["kind"], d["key"]) for d in report["differences"])
    assert kinds == [("extra_in_new", "4"), ("missing_in_new", "3"), ("value_changed", "2")]
    assert [(t["kind"], t["key"]) for t in report["tolerated"]] == [("rounding", "1")]


def test_sums_per_group():
    rows = [{"g": "A", "v": "1.5"}, {"g": "A", "v": "2"}, {"g": "B", "v": ""}]
    assert parity.sums_per_group(rows, "g", ["v"]) == {"A": {"v": Decimal("3.5")}, "B": {"v": Decimal(0)}}


def test_command_line_exit_code(capsys):
    assert parity.main(["parity.py", str(OLD), str(NEW)]) == 1
    assert "value_changed  key 4500000107|000020" in capsys.readouterr().out
    assert parity.main(["parity.py", str(OLD), str(OLD)]) == 0
