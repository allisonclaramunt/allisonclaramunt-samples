"""DEP-01: a GUID in an item file is allowed only as an all-zero placeholder."""

import uuid

import pytest

LOGICAL_ID = "00000000-0000-0000-0000-000000011901"
ZERO_ID = "00000000-0000-0000-0000-000000000000"


def made_up_id(name):
    """A stable GUID that is not a placeholder, built at test time. Example: made_up_id("a")."""
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, name + ".example"))


@pytest.mark.parametrize(
    "value",
    [
        ZERO_ID,                                   # the fully zero placeholder
        LOGICAL_ID,                                # a logicalId: zeros plus a counter in the last block
        "00000000-0000-0000-0000-0000000110FF",    # upper-case hex in the counter
    ],
)
def test_all_zero_placeholders_are_accepted(linter, value):
    assert linter.is_placeholder_guid(value) is True


def test_a_real_looking_guid_is_rejected(linter):
    assert linter.is_placeholder_guid(made_up_id("workspace")) is False


def test_a_guid_with_one_nonzero_early_block_is_rejected(linter):
    # Zeros everywhere except the fourth block: not a placeholder.
    # Built from its blocks, so this file itself holds no non-placeholder GUID.
    value = "-".join(["00000000", "0000", "0000", "0001", "000000000000"])

    assert linter.is_placeholder_guid(value) is False


def test_find_guids_reports_each_guid_with_its_line(linter):
    other = made_up_id("lakehouse")
    text = '{\n  "a": "%s",\n  "b": "%s", "c": "%s"\n}' % (ZERO_ID, LOGICAL_ID, other)

    assert linter.find_guids(text) == [(2, ZERO_ID), (3, LOGICAL_ID), (3, other)]


def test_item_with_placeholders_only_passes(linter, make_workspace, platform):
    root = make_workspace({
        "fabric/nb_load_sales.Notebook/.platform": platform("Notebook", "nb_load_sales", LOGICAL_ID),
        "fabric/nb_load_sales.Notebook/notebook-content.py": '# META "default_lakehouse": "%s"\n' % ZERO_ID,
    })

    assert linter.check_hardcoded_ids(root) == []


def test_hard_coded_id_is_flagged_in_any_item_file_with_its_line(linter, make_workspace, platform):
    hard_coded = made_up_id("lakehouse")
    root = make_workspace({
        "fabric/nb_load_sales.Notebook/.platform": platform("Notebook", "nb_load_sales", LOGICAL_ID),
        "fabric/nb_load_sales.Notebook/notebook-content.py": (
            "# Fabric notebook source\n"
            '# META "default_lakehouse": "%s"\n'
            '# META "default_lakehouse_workspace_id": "%s"\n' % (hard_coded, ZERO_ID)
        ),
    })

    findings = linter.check_hardcoded_ids(root)

    assert [(f.rule_id, f.file, f.line) for f in findings] == [
        ("DEP-01", "fabric/nb_load_sales.Notebook/notebook-content.py", 2),
    ]
    assert hard_coded in findings[0].message


def test_ids_in_the_config_export_are_not_item_ids(linter, make_workspace):
    # The config database is where environment IDs belong; the rule reads item files only.
    root = make_workspace({
        "config/load_table.csv": (
            "load_id,source_system,source_table,load_mode,row_filter,owner_pipeline,is_active\n"
            "1,SYS_A,KNA1,FULL,,pl_load_sales,1\n"
        ),
        "config/environment.csv": "name,workspace_id\ndev,%s\n" % made_up_id("dev"),
    })

    assert linter.check_hardcoded_ids(root) == []
