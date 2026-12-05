"""Every Fabric item in the samples would import through git sync: one test per item, plus repo-wide checks."""

from pathlib import Path

import pytest

from fabric_items import check_item, duplicate_logical_ids, find_items, logical_ids_by_type

ROOT = Path(__file__).resolve().parent.parent
ITEMS = find_items(ROOT / "projects")
INDEX = logical_ids_by_type(ITEMS)


def item_id(item):
    """Short test id: '<sample folder>/<item folder>'."""
    sample = item.parts[item.parts.index("projects") + 1]
    return "%s/%s" % (sample, item.name)


def test_samples_have_items():
    assert ITEMS, "no Fabric items found under projects/"


@pytest.mark.parametrize("item", ITEMS, ids=[item_id(i) for i in ITEMS])
def test_item_is_well_formed(item):
    problems = check_item(item, INDEX)
    assert not problems, "\n".join(problems)


def test_logical_ids_are_unique():
    duplicates = duplicate_logical_ids(ITEMS)
    assert not duplicates, "; ".join("%s used by %s" % (lid, [i.name for i in owners]) for lid, owners in duplicates.items())
