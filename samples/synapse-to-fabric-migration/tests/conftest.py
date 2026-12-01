"""Fixtures for the synapse-to-fabric-migration sample. Pure Python: no test here starts Spark.

What is here:
    mapping       migration/mapping.json
    graph_nb      the local cells of nb_ingest_graph (fabric-only cells skipped)
    graph_pages   GraphStub: a stub get_json(url) per tenant, serving the pages in data/graph/
The folders of the sample are in mig_paths.py.
"""

import json

import pytest

from mig_paths import DATA, GRAPH_NOTEBOOK, SAMPLE
from notebook_loader import load_notebook  # tools/ is on sys.path from the root conftest

GRAPH_FIRST_PAGE = "https://graph.microsoft.com/v1.0/users?$top=2"
GRAPH_PAGES = {
    "contoso": {
        GRAPH_FIRST_PAGE: "contoso_users_page1.json",
        "https://graph.microsoft.com/v1.0/users?$top=2&$skiptoken=contoso-page-2": "contoso_users_page2.json",
    },
    "fabrikam": {
        GRAPH_FIRST_PAGE: "fabrikam_users_page1.json",
    },
}


@pytest.fixture(scope="session")
def mapping():
    return json.loads((SAMPLE / "migration" / "mapping.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def graph_nb():
    return load_notebook(GRAPH_NOTEBOOK)


class GraphStub:
    """Stands in for Microsoft Graph for one tenant: serves the JSON files and records every URL asked for."""

    def __init__(self, tenant):
        self.pages = GRAPH_PAGES[tenant]
        self.requested = []

    def __call__(self, url):
        self.requested.append(url)
        if url not in self.pages:
            raise AssertionError("unexpected Graph URL: %s" % url)
        return json.loads((DATA / "graph" / self.pages[url]).read_text(encoding="utf-8"))


@pytest.fixture
def graph_pages():
    """graph_pages("contoso") -> a fresh stub for that tenant."""
    return GraphStub
