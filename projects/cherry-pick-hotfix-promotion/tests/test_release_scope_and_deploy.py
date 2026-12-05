"""release_scope.py, deploy_scoped.py and simple_yaml.py: the scope becomes exactly these fabric-cicd calls."""

from pathlib import Path

import pytest

from hotfix_test_support import load_project_module


@pytest.fixture(scope="module")
def scope_module():
    return load_project_module("release/release_scope.py")


@pytest.fixture(scope="module")
def deploy():
    return load_project_module("release/deploy_scoped.py")


@pytest.fixture(scope="module")
def yaml():
    return load_project_module("shared/simple_yaml.py")


class FakeFabricCicd(object):
    """Records every fabric-cicd call instead of talking to Fabric."""

    def __init__(self):
        self.calls = []

    def append_feature_flag(self, flag):
        self.calls.append(("flag", flag))

    def FabricWorkspace(self, **kwargs):
        self.calls.append(("workspace", kwargs))
        return "workspace-object"

    def publish_all_items(self, workspace, **kwargs):
        self.calls.append(("publish", workspace, kwargs))

    def unpublish_all_orphan_items(self, workspace, **kwargs):
        self.calls.append(("unpublish", workspace, kwargs))

    def names(self):
        return [call[0] for call in self.calls]


# ---------------------------------------------------------------------------
# The scope file
# ---------------------------------------------------------------------------

def test_qa_and_prod_release_the_same_single_folder(scope_module):
    qa, prod = scope_module.load_scope("QA"), scope_module.load_scope("PROD")
    assert qa["workspace_folder"] == prod["workspace_folder"] == "process"
    assert (qa["target_branch"], prod["target_branch"]) == ("qa", "prod")
    assert qa["unpublish_orphans"] is False and prod["unpublish_orphans"] is False
    assert qa["workspace_id"] != prod["workspace_id"]


def test_publish_arguments_follow_the_fabric_cicd_names(scope_module):
    scope = scope_module.load_scope("QA")
    assert scope_module.publish_arguments(scope) == {
        "item_name_exclude_regex": "^$",
        "folder_path_exclude_regex": "^/InDevelopment(?:/|$)",
    }
    assert scope_module.unpublish_arguments(scope) is None
    assert scope_module.feature_flags(scope) == ["enable_experimental_features", "enable_exclude_folder"]

    workspace = scope_module.workspace_arguments(scope, "repo", "credential")
    assert set(workspace) == {"workspace_id", "environment", "repository_directory", "item_type_in_scope",
                              "token_credential"}
    assert Path(workspace["repository_directory"]).as_posix() == "repo/fabric/process"


def test_items_to_include_adds_its_argument_and_flag(scope_module):
    scope = scope_module.load_scope("QA")
    scope["items_to_include"] = ["nb_transform_profitability.Notebook"]
    assert scope_module.publish_arguments(scope)["items_to_include"] == ["nb_transform_profitability.Notebook"]
    assert "enable_items_to_include" in scope_module.feature_flags(scope)


def test_missing_values_and_unknown_stage(scope_module, tmp_path):
    scope_file = tmp_path / "scope.yml"
    scope_file.write_text("QA:\n  target_branch: qa\n", encoding="utf-8")
    with pytest.raises(scope_module.ScopeError, match="missing workspace_folder"):
        scope_module.load_scope("QA", scope_file)
    with pytest.raises(scope_module.ScopeError, match="stage TEST is not in"):
        scope_module.load_scope("TEST")


def test_command_line_prints_one_value(scope_module, capsys):
    assert scope_module.main(["PROD", "workspace_id"]) == 0
    assert capsys.readouterr().out.strip() == "00000000-0000-0000-0000-0000000022c1"


# ---------------------------------------------------------------------------
# The release
# ---------------------------------------------------------------------------

def test_scoped_release_calls(deploy, project_dir):
    fake = FakeFabricCicd()
    scope = deploy.load_scope("QA")
    deploy.publish_scoped(fake, scope, str(project_dir), "credential")

    # flags first, then one workspace, one publish, and no deletion
    assert fake.names() == ["flag", "flag", "workspace", "publish"]
    workspace_kwargs = fake.calls[2][1]
    assert workspace_kwargs["workspace_id"] == "00000000-0000-0000-0000-0000000022b1"
    assert workspace_kwargs["environment"] == "QA"
    assert Path(workspace_kwargs["repository_directory"]).name == "process"
    assert fake.calls[3][2]["folder_path_exclude_regex"] == "^/InDevelopment(?:/|$)"


def test_orphan_clean_up_only_when_asked(deploy, project_dir):
    fake = FakeFabricCicd()
    scope = deploy.load_scope("QA")
    scope["unpublish_orphans"] = True
    deploy.publish_scoped(fake, scope, str(project_dir), "credential")
    assert fake.names()[-1] == "unpublish"
    assert fake.calls[-1][2] == {"item_name_exclude_regex": "^$"}


def test_release_stops_when_a_release_file_is_missing(deploy, project_dir, tmp_path):
    scope = deploy.load_scope("PROD")
    deploy.check_release_files(scope, str(project_dir))       # all there in this project
    (tmp_path / "fabric" / "process").mkdir(parents=True)
    with pytest.raises(deploy.ReleaseStopped) as stopped:
        deploy.check_release_files(scope, str(tmp_path))
    assert "release/deploy_scoped.py" in str(stopped.value) and "fabric/process/parameter.yml" in str(stopped.value)


def test_credential_variables_are_named_never_shown(deploy):
    with pytest.raises(deploy.ReleaseStopped) as stopped:
        deploy.read_credential_variables({"SP_TENANT_ID": "t", "SP_APP_SECRET": "very-secret-value"})
    assert "SP_APP_ID" in str(stopped.value)
    assert "very-secret-value" not in str(stopped.value)
    assert deploy.read_credential_variables({"SP_TENANT_ID": "t", "SP_APP_ID": "a", "SP_APP_SECRET": "s"}) == ("t", "a", "s")


# ---------------------------------------------------------------------------
# The small YAML reader
# ---------------------------------------------------------------------------

def test_yaml_subset(yaml):
    text = ('# comment\nchange: fix-a   # trailing comment\nflag: false\nitems: ["a,b", c]\n'
            'QA:\n  pattern: "^/In(?:/|$)"\n  empty: []\n')
    assert yaml.read_settings(text) == {
        "change": "fix-a", "flag": False, "items": ["a,b", "c"],
        "QA": {"pattern": "^/In(?:/|$)", "empty": []},
    }


def test_yaml_errors(yaml):
    with pytest.raises(yaml.SettingsError, match="no block is open"):
        yaml.read_settings("  key: value\n")
    with pytest.raises(yaml.SettingsError, match="no 'key: value'"):
        yaml.read_settings("just text\n")
