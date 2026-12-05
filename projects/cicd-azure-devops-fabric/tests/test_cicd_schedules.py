"""Pipeline schedules per stage: off in git and DEV, on in QA, off in PROD, and always a pair Fabric accepts."""

import json

import pytest

ITEM = "pl_daily_load.DataPipeline"
SCHEDULES_PATH = ITEM + "/.schedules"

ENABLED_RULE = {
    "find_value": r'"enabled":\s*(true|false)',
    "replace_value": {"DEV": "false", "QA": "true", "PROD": "false"},
    "is_regex": "true",
    "item_type": "DataPipeline",
    "item_name": "pl_daily_load",
    "file_path": "**/.schedules",
}
CONTROL_RULE = {
    "find_value": r'"enabledControlType":\s*"(UserEnabled|UserDisabled)"',
    "replace_value": {"DEV": "UserDisabled", "QA": "UserEnabled", "PROD": "UserDisabled"},
    "is_regex": "true",
    "item_type": "DataPipeline",
    "item_name": "pl_daily_load",
    "file_path": "**/.schedules",
}


def schedules_text(enabled, control, schedules=1):
    """A small .schedules file with the given pair, repeated for several schedules."""
    one = {"enabled": enabled, "enabledControlType": control, "jobType": "Execute",
           "configuration": {"type": "Daily", "times": ["02:00"]}}
    return json.dumps({"schedules": [dict(one) for _ in range(schedules)]}, indent=2)


@pytest.fixture
def rules(sample_module):
    return sample_module("deploy/schedule_rules.py")


@pytest.fixture
def sample_paths(sample_dir):
    return sample_dir / "fabric" / ITEM, sample_dir / "deploy" / "parameter.yml"


def release(rules, text, entries, stage):
    """The text the release would write for pl_daily_load in a stage."""
    return rules.apply_find_replace(text, entries, stage, "DataPipeline", "pl_daily_load", SCHEDULES_PATH)


def test_git_holds_the_schedule_switched_off_and_valid(rules, sample_paths):
    item_folder, _ = sample_paths
    text = (item_folder / ".schedules").read_text(encoding="utf-8")
    assert rules.enabled_flags(text) == [False]
    assert '"enabledControlType": "UserDisabled"' in text
    assert rules.schedule_problems(text) == []


@pytest.mark.parametrize("stage, enabled, control", [
    ("DEV", False, "UserDisabled"),
    ("QA", True, "UserEnabled"),
    ("PROD", False, "UserDisabled"),
])
def test_sample_release_switches_the_schedule_per_stage(rules, sample_paths, stage, enabled, control):
    item_folder, parameter_file = sample_paths
    text = rules.released_schedules(item_folder, parameter_file, stage)
    schedule = json.loads(text)["schedules"][0]
    assert schedule["enabled"] is enabled
    assert schedule["enabledControlType"] == control
    assert rules.schedule_problems(text) == []
    # Nothing else in the file moves: the time stays
    assert schedule["configuration"]["times"] == ["02:00"]


@pytest.mark.parametrize("stage, enabled", [("DEV", False), ("QA", True), ("PROD", False)])
def test_git_flipped_to_on_still_gives_the_stage_value(rules, stage, enabled):
    # Someone commits the schedule switched on: the pattern matches true as well as false
    text = release(rules, schedules_text(True, "UserEnabled"), [ENABLED_RULE, CONTROL_RULE], stage)
    assert rules.enabled_flags(text) == [enabled]
    assert rules.schedule_problems(text) == []


def test_the_pair_check_reports_an_enabled_value_without_its_control_type(rules):
    # Fabric validates the two fields together: the check reports a pair that does not match
    committed = schedules_text(True, "UserEnabled")
    dev_text = release(rules, committed, [ENABLED_RULE], "DEV")
    assert rules.enabled_flags(dev_text) == [False]
    assert rules.schedule_problems(dev_text) == [
        "schedule 1: 'enabled' is required to be true when 'enabledControlType' is 'UserEnabled'"
    ]
    # And the other way round in QA, from a file committed switched off
    qa_text = release(rules, schedules_text(False, "UserDisabled"), [ENABLED_RULE], "QA")
    assert rules.schedule_problems(qa_text) == [
        "schedule 1: 'enabled' is required to be false when 'enabledControlType' is 'UserDisabled'"
    ]


def test_both_rules_together_give_a_valid_pair(rules):
    text = release(rules, schedules_text(False, "UserEnabled"), [ENABLED_RULE, CONTROL_RULE], "DEV")
    assert rules.schedule_problems(text) == []


def test_rule_for_another_pipeline_leaves_the_file_unchanged(rules):
    text = schedules_text(False, "UserDisabled")
    other = rules.apply_find_replace(text, [ENABLED_RULE, CONTROL_RULE], "QA", "DataPipeline",
                                     "pl_weekly_export", "pl_weekly_export.DataPipeline/.schedules")
    assert other == text


def test_rule_does_not_touch_the_pipeline_definition(rules):
    pipeline_json = '{"properties": {"enabled": false}}'
    result = rules.apply_find_replace(pipeline_json, [ENABLED_RULE], "QA", "DataPipeline", "pl_daily_load",
                                      ITEM + "/pipeline-content.json")
    assert result == pipeline_json


def test_a_rule_changes_every_schedule_of_the_file(rules):
    # find_replace cannot pick one schedule out of several: all of them follow the stage value
    text = release(rules, schedules_text(False, "UserDisabled", schedules=3), [ENABLED_RULE, CONTROL_RULE], "QA")
    assert rules.enabled_flags(text) == [True, True, True]


def test_missing_control_type_is_accepted(rules):
    assert rules.schedule_problems('{"schedules": [{"enabled": false}]}') == []


def test_enabled_must_be_a_real_boolean(rules):
    assert rules.schedule_problems('{"schedules": [{"enabled": "yes"}]}') == [
        "schedule 1: 'enabled' must be true or false, got 'yes'"
    ]


def test_regex_without_capture_group_is_rejected(rules):
    with pytest.raises(ValueError):
        rules.replace_capture_group('"enabled": false', r'"enabled":\s*false', "true")


def test_plain_entry_replaces_its_find_value(rules):
    entry = {"find_value": "gold-dev", "replace_value": {"QA": "gold-qa"}}
    assert rules.apply_entry("host gold-dev.sql", entry, "QA") == "host gold-qa.sql"
    # No value for the stage: nothing changes
    assert rules.apply_entry("host gold-dev.sql", entry, "PROD") == "host gold-dev.sql"


def test_main_reports_the_stage_and_returns_0(rules, sample_paths, capsys):
    item_folder, parameter_file = sample_paths
    assert rules.main([str(item_folder), str(parameter_file), "QA"]) == 0
    assert "pl_daily_load.DataPipeline in QA: enabled = [True]" in capsys.readouterr().out
