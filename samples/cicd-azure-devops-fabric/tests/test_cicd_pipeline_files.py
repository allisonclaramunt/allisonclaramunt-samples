"""Structural checks of the pipeline YAML, the publish profile and the release scripts.

No YAML library: the checks read the text, which is enough to prove the order of stages and steps.
"""

import re
import xml.etree.ElementTree as ElementTree

import pytest

YAML_FILES = [
    "pipelines/ci-validate.yml",
    "pipelines/cd-release.yml",
    "pipelines/templates/release-stage.yml",
    "pipelines/weekly-config-export.yml",
    "deploy/parameter.yml",
    "deploy/environments.yml",
]


def read(sample_dir, relative_path):
    """Text of a sample file."""
    return (sample_dir / relative_path).read_text(encoding="utf-8")


def position(text, fragment):
    """Index of a fragment in a text; fails the test when it is missing."""
    index = text.find(fragment)
    assert index >= 0, "missing: %s" % fragment
    return index


def stage_block(text, stage):
    """The text of one '- stage: X' block, up to the next stage."""
    start = position(text, "- stage: %s\n" % stage)
    following = text.find("- stage: ", start + 1)
    if following < 0:
        return text[start:]
    return text[start:following]


@pytest.mark.parametrize("relative_path", YAML_FILES)
def test_yaml_files_have_a_clean_shape(sample_dir, relative_path):
    for number, line in enumerate(read(sample_dir, relative_path).splitlines(), start=1):
        # YAML forbids tabs for indentation; this repository indents by two spaces
        assert "\t" not in line, "%s:%d has a tab" % (relative_path, number)
        indent = len(line) - len(line.lstrip(" "))
        assert indent % 2 == 0, "%s:%d has an odd indentation" % (relative_path, number)


def test_cd_stages_run_dev_qa_prod_in_order(sample_dir):
    text = read(sample_dir, "pipelines/cd-release.yml")
    stages = re.findall(r"^  - stage: (\w+)$", text, flags=re.MULTILINE)
    assert stages == ["BUILD", "DEV", "QA", "PROD"]
    assert "dependsOn: BUILD" in stage_block(text, "DEV")
    assert "dependsOn: DEV" in stage_block(text, "QA")
    assert "dependsOn: QA" in stage_block(text, "PROD")


def test_cd_every_stage_uses_its_own_environment_and_variable_group(sample_dir):
    text = read(sample_dir, "pipelines/cd-release.yml")
    for stage in ("DEV", "QA", "PROD"):
        block = stage_block(text, stage)
        assert "template: templates/release-stage.yml" in block
        assert "environment: fabric-%s" % stage.lower() in block
        assert "variableGroup: vg-release-%s" % stage.lower() in block


def test_cd_builds_one_artifact_and_runs_only_from_main(sample_dir):
    text = read(sample_dir, "pipelines/cd-release.yml")
    assert "artifact: release" in stage_block(text, "BUILD")
    assert "include:\n      - main" in text
    assert "pr: none" in text
    # The stages deploy the artifact of this run, so all stages get the same commit
    template = read(sample_dir, "pipelines/templates/release-stage.yml")
    assert "download: current" in template


def test_release_stage_runs_steps_in_order(sample_dir):
    template = read(sample_dir, "pipelines/templates/release-stage.yml")
    # Only the steps, not the header comment that lists them
    text = template[position(template, "          steps:"):]
    ordered_fragments = [
        "download: current",
        "00_backup_config_rows.sql",
        "/Action:DeployReport",
        "/Action:Publish",
        "10_config_rows_merge.sql",
        "deploy/deploy.py",
        "deploy/post_deploy_check.py",
        "20_post_release_checks.sql",
    ]
    positions = [position(text, fragment) for fragment in ordered_fragments]
    assert positions == sorted(positions)


def test_release_stage_is_a_deployment_job_with_key_vault_secrets(sample_dir):
    text = read(sample_dir, "pipelines/templates/release-stage.yml")
    assert "- deployment: release_${{ parameters.stage }}" in text
    assert "environment: ${{ parameters.environment }}" in text
    assert "- group: ${{ parameters.variableGroup }}" in text
    assert "default: '<service-connection>'" in text
    # Secrets are mapped from the variable group, never written as values
    assert text.count("SP_APP_SECRET: $(sp-app-secret)") == 2


def test_ci_runs_every_check_without_a_trigger(sample_dir):
    text = read(sample_dir, "pipelines/ci-validate.yml")
    assert "trigger: none" in text
    for script in ("check_item_definitions.py", "check_item_names.py",
                   "find_hardcoded_ids.py", "check_parameter_coverage.py", "pytest tests"):
        assert script in text
    # CI never needs a secret or a service connection
    assert "azureSubscription" not in text
    assert "group:" not in text


def test_weekly_export_is_scheduled_and_commits_to_its_branch(sample_dir):
    text = read(sample_dir, "pipelines/weekly-config-export.yml")
    cron = re.search(r"cron: '([^']+)'", text).group(1)
    fields = cron.split()
    assert len(fields) == 5
    assert fields[4] == "1"  # Monday: once a week
    assert "always: true" in text
    assert "value: config-export" in text
    assert "-Encoding utf8" in text
    # Commit only after the export, and only when something changed
    assert position(text, "Export-Csv") < position(text, "git diff --cached --quiet") < position(text, "git commit")


def test_publish_profile_keeps_what_the_stage_owns(sample_dir):
    profile = ElementTree.parse(str(sample_dir / "sql" / "release" / "sqldb_meta.publish.xml"))
    namespace = {"msb": "http://schemas.microsoft.com/developer/msbuild/2003"}
    properties = {}
    for element in profile.getroot().find("msb:PropertyGroup", namespace):
        properties[element.tag.split("}")[1]] = element.text
    assert properties["DropIndexesNotInSource"] == "False"
    assert properties["BlockOnPossibleDataLoss"] == "True"
    assert properties["DropObjectsNotInSource"] == "False"
    assert "Users" in properties["ExcludeObjectTypes"].split(";")
    # The reason is written next to the setting
    assert "must not try to drop them" in read(sample_dir, "sql/release/sqldb_meta.publish.xml")


def sql_code(text):
    """T-SQL without its comments, so the checks read the statements only."""
    without_blocks = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    return re.sub(r"--[^\n]*", "", without_blocks)


def test_merge_is_idempotent_and_never_deletes(sample_dir):
    text = sql_code(read(sample_dir, "sql/release/10_config_rows_merge.sql")).upper()
    assert text.count("MERGE META.") == 2
    assert "WHEN NOT MATCHED BY SOURCE" not in text
    assert "DELETE" not in text
    # An update only when a value differs, so the second run changes nothing
    assert text.count("WHEN MATCHED AND (") == 2
    # Each stage keeps its own load state
    assert "LAST_LOAD_UTC" not in text


def test_backup_runs_on_release_id_and_keeps_existing_backups(sample_dir):
    text = read(sample_dir, "sql/release/00_backup_config_rows.sql")
    assert "N'$(release_id)'" in text
    assert "LIKE N'%[^A-Za-z0-9_]%'" in text
    assert "Kept existing backup" in text
    assert "N'load_table'" in text and "N'column_map'" in text
