"""deploy.py builds the right fabric-cicd arguments per stage (fabric-cicd and azure-identity mocked).

Also covers the stage settings, the credential variables and the post-deployment item check.
"""

import io
import json
import re
import sys
import types

import pytest

SP_VARIABLES = {"SP_TENANT_ID": "tenant-for-test", "SP_APP_ID": "app-for-test", "SP_APP_SECRET": "value-for-test"}

EXPECTED_WORKSPACE = {
    "DEV": "00000000-0000-0000-0000-00000000a100",
    "QA": "00000000-0000-0000-0000-00000000b100",
    "PROD": "00000000-0000-0000-0000-00000000c100",
}


class FakeCredential:
    """Stands in for azure.identity.ClientSecretCredential."""

    def __init__(self, tenant_id, app_id, secret):
        self.tenant_id = tenant_id
        self.app_id = app_id
        self.secret = secret


def fake_fabric_cicd():
    """A fake fabric_cicd module that records every call."""
    module = types.ModuleType("fabric_cicd")
    module.calls = []

    class FabricWorkspace:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            module.calls.append(("FabricWorkspace", kwargs))

    def publish_all_items(workspace, item_name_exclude_regex=None):
        module.calls.append(("publish_all_items", workspace, item_name_exclude_regex))

    def unpublish_all_orphan_items(workspace, item_name_exclude_regex=None):
        module.calls.append(("unpublish_all_orphan_items", workspace, item_name_exclude_regex))

    module.FabricWorkspace = FabricWorkspace
    module.publish_all_items = publish_all_items
    module.unpublish_all_orphan_items = unpublish_all_orphan_items
    return module


@pytest.fixture
def mocked_release(monkeypatch):
    """Fake fabric_cicd and azure.identity in sys.modules, and the credential variables set."""
    fabric_cicd = fake_fabric_cicd()
    azure = types.ModuleType("azure")
    identity = types.ModuleType("azure.identity")
    identity.ClientSecretCredential = FakeCredential
    azure.identity = identity
    monkeypatch.setitem(sys.modules, "fabric_cicd", fabric_cicd)
    monkeypatch.setitem(sys.modules, "azure", azure)
    monkeypatch.setitem(sys.modules, "azure.identity", identity)
    for name, value in SP_VARIABLES.items():
        monkeypatch.setenv(name, value)
    return fabric_cicd


@pytest.fixture
def deploy(sample_module):
    return sample_module("deploy/deploy.py")


@pytest.fixture
def release_config(sample_module):
    return sample_module("deploy/fabric_release_config.py")


@pytest.fixture
def post_check(sample_module):
    return sample_module("deploy/post_deploy_check.py")


def test_module_imports_without_fabric_cicd(deploy):
    # fabric_cicd is imported inside main() only
    assert "fabric_cicd" not in vars(deploy)


@pytest.mark.parametrize("stage", ["DEV", "QA", "PROD"])
def test_main_builds_the_arguments_of_each_stage(deploy, mocked_release, sample_dir, stage):
    assert deploy.main(["--environment", stage]) == 0

    workspace_call, publish_call, unpublish_call = mocked_release.calls
    # Step 1: the workspace of the stage, with the stage name for parameter.yml
    name, kwargs = workspace_call
    assert name == "FabricWorkspace"
    assert kwargs["workspace_id"] == EXPECTED_WORKSPACE[stage]
    assert kwargs["environment"] == stage
    assert kwargs["repository_directory"] == str(sample_dir / "fabric")
    assert kwargs["item_type_in_scope"] == ["Notebook", "DataPipeline"]
    # Step 2: the service principal from the environment variables
    credential = kwargs["token_credential"]
    assert (credential.tenant_id, credential.app_id) == ("tenant-for-test", "app-for-test")
    # Step 3: publish, then orphan cleanup, both with the "nothing excluded" pattern
    assert publish_call[0] == "publish_all_items"
    assert unpublish_call[0] == "unpublish_all_orphan_items"
    assert publish_call[1] is unpublish_call[1]
    assert publish_call[2] == "^$"
    assert unpublish_call[2] == "^$"


def test_unknown_stage_is_rejected(deploy, mocked_release):
    with pytest.raises(SystemExit):
        deploy.main(["--environment", "TEST"])
    assert mocked_release.calls == []


def test_missing_secret_stops_before_publishing(deploy, mocked_release, monkeypatch):
    monkeypatch.delenv("SP_APP_SECRET")
    with pytest.raises(Exception) as error:
        deploy.main(["--environment", "QA"])
    assert type(error.value).__name__ == "ReleaseConfigError"
    assert "SP_APP_SECRET" in str(error.value)
    # The message names the variable, never a value
    assert "value-for-test" not in str(error.value)
    assert mocked_release.calls == []


def test_exclusion_pattern_never_empty(deploy):
    assert deploy.exclusion_pattern([]) == "^$"
    for item_name in ("nb_hello_gold", "pl_daily_load"):
        assert re.search(deploy.exclusion_pattern([]), item_name) is None


def test_exclusion_pattern_matches_exact_names_only(deploy):
    pattern = deploy.exclusion_pattern(["nb_draft_report", "pl_daily_load"])
    assert pattern == "^(nb_draft_report|pl_daily_load)$"
    assert re.search(pattern, "nb_draft_report")
    assert re.search(pattern, "pl_daily_load")
    assert re.search(pattern, "pl_daily_load_v2") is None


def test_stage_exclusions_reach_fabric_cicd(deploy, mocked_release, tmp_path, monkeypatch):
    settings = tmp_path / "environments.yml"
    settings.write_text('QA:\n  workspace_id: "00000000-0000-0000-0000-00000000b100"\n'
                        '  exclude_items: ["nb_draft_report"]\n', encoding="utf-8")
    original = deploy.load_stage_settings

    def load_from_tmp(stage):
        return original(stage, settings)

    monkeypatch.setattr(deploy, "load_stage_settings", load_from_tmp)
    deploy.main(["--environment", "QA"])
    assert mocked_release.calls[1][2] == "^(nb_draft_report)$"


def test_settings_reader_reads_lists_and_text(release_config):
    text = '# comment\nDEV:\n  workspace_id: "w1"\n  exclude_items: []\nQA:\n  workspace_id: w2\n  exclude_items: ["a", "b"]\n'
    assert release_config.read_stage_settings(text) == {
        "DEV": {"workspace_id": "w1", "exclude_items": []},
        "QA": {"workspace_id": "w2", "exclude_items": ["a", "b"]},
    }


def test_stage_missing_in_settings_is_an_error(release_config, tmp_path):
    settings = tmp_path / "environments.yml"
    settings.write_text('DEV:\n  workspace_id: "w1"\n', encoding="utf-8")
    with pytest.raises(release_config.ReleaseConfigError):
        release_config.load_stage_settings("PROD", settings)


def test_sample_environments_cover_three_stages(release_config, sample_dir):
    text = (sample_dir / "deploy" / "environments.yml").read_text(encoding="utf-8")
    settings = release_config.read_stage_settings(text)
    assert list(settings) == ["DEV", "QA", "PROD"]
    for stage, workspace_id in EXPECTED_WORKSPACE.items():
        assert settings[stage]["workspace_id"] == workspace_id


def fake_opener(pages):
    """An opener that returns the given JSON pages one after the other."""
    requests = []

    def opener(request):
        requests.append(request)
        return io.BytesIO(json.dumps(pages[len(requests) - 1]).encode("utf-8"))

    opener.requests = requests
    return opener


def test_fetch_follows_continuation_pages(post_check):
    pages = [
        {"value": [{"type": "Notebook", "displayName": "nb_hello_gold"}], "continuationUri": "https://next.example.com/page2"},
        {"value": [{"type": "DataPipeline", "displayName": "pl_daily_load"}]},
    ]
    opener = fake_opener(pages)

    items = post_check.fetch_workspace_items("00000000-0000-0000-0000-00000000b100", "token-for-test", opener)

    assert items == {("Notebook", "nb_hello_gold"), ("DataPipeline", "pl_daily_load")}
    assert opener.requests[0].full_url.endswith("/workspaces/00000000-0000-0000-0000-00000000b100/items")
    assert opener.requests[1].full_url == "https://next.example.com/page2"


def test_post_check_reports_missing_items(post_check, sample_dir):
    repo_items = post_check.read_repo_items(sample_dir / "fabric")
    assert repo_items == {("Notebook", "nb_hello_gold"), ("DataPipeline", "pl_daily_load")}

    deployed = {("Notebook", "nb_hello_gold")}
    assert post_check.missing_items(post_check.expected_items(repo_items, []), deployed) == [
        ("DataPipeline", "pl_daily_load")
    ]
    # An excluded item is not expected in the stage
    assert post_check.missing_items(post_check.expected_items(repo_items, ["pl_daily_load"]), deployed) == []
