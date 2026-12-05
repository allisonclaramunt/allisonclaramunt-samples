"""nb_ingest_graph: paging follows @odata.nextLink, records are flattened, every row carries its tenant."""

import io
import json
import urllib.error

import pytest

from conftest import GRAPH_FIRST_PAGE  # noqa: F401  (pytest puts the tests folder on sys.path)


def test_paging_follows_next_link_to_the_last_page(graph_nb, graph_pages):
    stub = graph_pages("contoso")
    pages = graph_nb.fetch_all_pages(GRAPH_FIRST_PAGE, stub)
    assert [len(page) for page in pages] == [2, 1]
    assert stub.requested == [GRAPH_FIRST_PAGE, "https://graph.microsoft.com/v1.0/users?$top=2&$skiptoken=contoso-page-2"]


def test_a_single_page_needs_one_call(graph_nb, graph_pages):
    stub = graph_pages("fabrikam")
    assert [len(p) for p in graph_nb.fetch_all_pages(GRAPH_FIRST_PAGE, stub)] == [2]
    assert len(stub.requested) == 1


def test_a_repeating_next_link_stops_with_an_error(graph_nb):
    def loop(url):
        return {"value": [{"id": "x"}], "@odata.nextLink": "https://graph.microsoft.com/v1.0/users?$skiptoken=same"}

    with pytest.raises(RuntimeError, match="repeats a link"):
        graph_nb.fetch_all_pages(GRAPH_FIRST_PAGE, loop)


def test_max_pages_is_a_hard_stop(graph_nb):
    def endless(url):
        return {"value": [], "@odata.nextLink": url + "x"}

    with pytest.raises(RuntimeError, match="passed 5 pages"):
        graph_nb.fetch_all_pages(GRAPH_FIRST_PAGE, endless, max_pages=5)


def test_every_row_carries_its_tenant(graph_nb, graph_pages):
    contoso = graph_nb.ingest_tenant("contoso", "users", graph_pages("contoso"), page_size=2)
    fabrikam = graph_nb.ingest_tenant("fabrikam", "users", graph_pages("fabrikam"), page_size=2)
    assert [r["tenant_id"] for r in contoso] == ["contoso"] * 3
    assert [r["tenant_id"] for r in fabrikam] == ["fabrikam"] * 2
    assert [r["_page_no"] for r in contoso] == ["1", "1", "2"]
    assert all(r["_resource"] == "users" for r in contoso + fabrikam)
    assert set(r["displayName"].split()[0] for r in contoso) == {"Contoso"}
    graph_nb.assert_single_tenant(contoso, "contoso")


def test_records_are_flattened_to_text(graph_nb, graph_pages):
    rows = graph_nb.ingest_tenant("contoso", "users", graph_pages("contoso"), page_size=2)
    first, second, third = rows
    assert first["onPremisesExtensionAttributes_extensionAttribute1"] == "PL01"
    assert first["onPremisesExtensionAttributes_extensionAttribute2"] == ""  # null -> ''
    assert first["accountEnabled"] == "true" and second["accountEnabled"] == "false"
    assert json.loads(first["assignedLicenses"])[0]["skuId"].startswith("00000000-")
    assert second["jobTitle"] == ""
    assert "jobTitle" not in third  # missing in the record; bronze_columns fills it
    assert not any(key.startswith("_odata") or key.startswith("@") for row in rows for key in row)


def test_bronze_columns_are_the_union_with_tenant_first(graph_nb, graph_pages):
    rows = graph_nb.ingest_tenant("contoso", "users", graph_pages("contoso"), page_size=2)
    columns = graph_nb.bronze_columns(rows)
    assert columns[0] == "tenant_id" and "jobTitle" in columns
    tuples = graph_nb.rows_as_tuples(rows, columns)
    assert tuples[2][columns.index("jobTitle")] == ""
    assert all(len(t) == len(columns) for t in tuples)


def test_a_row_of_another_tenant_stops_the_write(graph_nb, graph_pages):
    rows = graph_nb.ingest_tenant("contoso", "users", graph_pages("contoso"), page_size=2)
    rows.append({"tenant_id": "fabrikam", "id": "x"})
    with pytest.raises(ValueError, match="other tenants"):
        graph_nb.assert_single_tenant(rows, "contoso")


@pytest.mark.parametrize("bad", ["contoso' OR 1=1 --", "Contoso", "", None, "a"])
def test_replace_condition_takes_tenant_codes_only(graph_nb, bad):
    with pytest.raises(ValueError):
        graph_nb.replace_condition(bad)


def test_replace_condition_of_one_tenant(graph_nb):
    assert graph_nb.replace_condition("fabrikam") == "tenant_id = 'fabrikam'"


def test_http_retries_after_429_then_returns_the_page(graph_nb):
    calls = []

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def opener(request, timeout):
        calls.append(request.get_header("Authorization"))
        if len(calls) == 1:
            raise urllib.error.HTTPError(request.full_url, 429, "Too Many Requests", {"Retry-After": "0"}, None)
        return Response(b'{"value": [{"id": "1"}]}')

    body = graph_nb.http_get_json(GRAPH_FIRST_PAGE, "token-for-test", opener=opener)
    assert body == {"value": [{"id": "1"}]}
    assert calls == ["Bearer token-for-test"] * 2


def test_http_does_not_retry_a_client_error(graph_nb):
    def opener(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {}, None)

    with pytest.raises(urllib.error.HTTPError):
        graph_nb.http_get_json(GRAPH_FIRST_PAGE, "token-for-test", opener=opener)
