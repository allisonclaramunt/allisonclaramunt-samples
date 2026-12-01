"""Shared helpers of the release scripts: stage settings and the service-principal credential.

Used by deploy.py and post_deploy_check.py. Standard library only, so the module imports
on any agent; azure-identity is imported only when a credential is built.
"""

import os
from pathlib import Path

STAGES = ("DEV", "QA", "PROD")

# Environment variables the release pipeline fills from the Key Vault-linked variable group
CREDENTIAL_VARIABLES = ("SP_TENANT_ID", "SP_APP_ID", "SP_APP_SECRET")

DEFAULT_SETTINGS_FILE = Path(__file__).resolve().parent / "environments.yml"


class ReleaseConfigError(Exception):
    """A release setting is missing or wrong. The message never holds a secret value."""


def unquote(text):
    """Strip one pair of surrounding quotes.

    Example: unquote('"abc"') -> 'abc'; unquote('abc') -> 'abc'
    """
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        return text[1:-1]
    return text


def parse_value(raw):
    """Turn a settings value into a string or a list of strings.

    Example: parse_value('"abc"') -> 'abc'; parse_value('["nb_a", "pl_b"]') -> ['nb_a', 'pl_b']; parse_value('[]') -> []
    """
    raw = raw.strip()
    # Inline list: [a, b]
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        if not inner:
            return []
        return [unquote(part) for part in inner.split(",")]
    # Plain or quoted text
    return unquote(raw)


def read_stage_settings(text):
    """Read environments.yml: one block per stage, one 'key: value' per line.

    Only the small YAML subset this file uses is read (no PyYAML on the agent needed).
    Example: read_stage_settings('QA:\\n  workspace_id: "x"\\n') -> {"QA": {"workspace_id": "x"}}
    """
    settings = {}
    current_stage = None
    for line in text.splitlines():
        content = line.strip()
        # Step 1: skip blank lines and comments
        if not content or content.startswith("#"):
            continue
        # Step 2: a line without indentation opens a stage block
        if not line[0].isspace():
            current_stage = content.rstrip(":").strip()
            settings[current_stage] = {}
            continue
        # Step 3: an indented line is one setting of the current stage
        key, _, value = content.partition(":")
        settings[current_stage][key.strip()] = parse_value(value)
    return settings


def load_stage_settings(stage, settings_file=DEFAULT_SETTINGS_FILE):
    """Return the settings of one stage, checked.

    Example: load_stage_settings("QA") -> {"workspace_id": "...", "workspace_name": "...", "exclude_items": []}
    """
    # Step 1: only the three known stages
    if stage not in STAGES:
        raise ReleaseConfigError("Unknown stage '%s'. Use one of: %s." % (stage, ", ".join(STAGES)))
    # Step 2: the stage must be in the file
    settings = read_stage_settings(Path(settings_file).read_text(encoding="utf-8"))
    if stage not in settings:
        raise ReleaseConfigError("Stage '%s' is missing in %s." % (stage, settings_file))
    # Step 3: a workspace ID is required
    stage_settings = settings[stage]
    if not stage_settings.get("workspace_id"):
        raise ReleaseConfigError("Stage '%s' has no workspace_id." % stage)
    stage_settings.setdefault("exclude_items", [])
    return stage_settings


def read_credential_variables(environ=None):
    """Read the service-principal values from environment variables.

    Raises ReleaseConfigError naming the missing variables (never their values).
    Example: read_credential_variables({"SP_TENANT_ID": "t", "SP_APP_ID": "a", "SP_APP_SECRET": "s"}) -> ("t", "a", "s")
    """
    if environ is None:
        environ = os.environ
    # Step 1: list what is missing, so the release log says exactly which variable to map
    missing = [name for name in CREDENTIAL_VARIABLES if not environ.get(name)]
    if missing:
        raise ReleaseConfigError(
            "Missing environment variables: %s. Map them from the Key Vault variable group." % ", ".join(missing)
        )
    # Step 2: return them in a fixed order
    return tuple(environ[name] for name in CREDENTIAL_VARIABLES)


def service_principal_credential(environ=None):
    """Build an azure-identity credential for the release service principal.

    Example: service_principal_credential() -> ClientSecretCredential for SP_APP_ID in SP_TENANT_ID
    """
    tenant_id, app_id, secret = read_credential_variables(environ)
    # Imported here, so the module loads on machines without azure-identity
    from azure.identity import ClientSecretCredential

    return ClientSecretCredential(tenant_id, app_id, secret)
