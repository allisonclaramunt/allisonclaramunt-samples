# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse": "00000000-0000-0000-0000-0000000040b1",
# META       "default_lakehouse_name": "lh_bronze",
# META       "default_lakehouse_workspace_id": "00000000-0000-0000-0000-0000000040c1"
# META     }
# META   }
# META }

# MARKDOWN ********************

# # nb_ingest_graph
# Loads one Microsoft Graph resource (for example `users`) of **one tenant** into Bronze.
# 
# The pipeline `pl_ingest_graph` runs this notebook once per active row of `meta.graph_tenant`, so one run
# only ever holds the token, the rows and the write of a single tenant.
# 
# **Steps**
# 1. Get an app token for the tenant (client credentials; the app key comes from Key Vault).
# 2. Read every page: follow `@odata.nextLink` until the last page.
# 3. Flatten each JSON record into one row of text columns.
# 4. Stamp `tenant_id` on every row, check that no row of another tenant slipped in.
# 5. Replace only this tenant's rows in `lh_bronze.graph_<resource>` (Delta `replaceWhere` on `tenant_id`).

# MARKDOWN ********************

# ## Parameters
# | Parameter | Example | Meaning |
# |---|---|---|
# | `tenant_id` | `contoso` | Short code of the tenant, stamped on every row |
# | `directory_id` | all-zero placeholder | The tenant's Entra directory id |
# | `app_id` | all-zero placeholder | Client id of the app registration in that tenant |
# | `secret_name` | `graph-app-contoso` | Key Vault secret holding the app key |
# | `key_vault_url` | `<key-vault-url>` | Key Vault URL, bound per stage by `parameter.yml` |
# | `resource` | `users` | Graph resource under `/v1.0/` |
# | `page_size` | `100` | `$top` of each page |

# PARAMETERS CELL ********************

tenant_id = "contoso"
directory_id = "00000000-0000-0000-0000-0000000040d1"
app_id = "00000000-0000-0000-0000-0000000040f1"
secret_name = "graph-app-contoso"
key_vault_url = "<key-vault-url>"
resource = "users"
page_size = 100

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# MARKDOWN ********************

# ## HTTP
# Every Graph call goes through `http_get_json`. The paging code receives a `get_json(url)` function, so the
# tests hand it a stub that serves JSON pages from `data/graph/` and no network is needed.

# CELL ********************

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

GRAPH_ROOT = "https://graph.microsoft.com/v1.0"
NEXT_LINK = "@odata.nextLink"
RETRY_STATUSES = (429, 503, 504)
TENANT_CODE = re.compile(r"^[a-z][a-z0-9_]{1,30}$")


def http_get_json(url, token, retries=3, opener=urllib.request.urlopen):
    """GET one Graph URL and return the parsed JSON. Waits and retries on 429 / 503 / 504 (Retry-After)."""
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/json"})
    for attempt in range(retries + 1):
        try:
            with opener(request, timeout=60) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            if error.code not in RETRY_STATUSES or attempt == retries:
                raise
            time.sleep(int(error.headers.get("Retry-After", "5")))
    raise RuntimeError("unreachable")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# MARKDOWN ********************

# ## Paging and flattening

# CELL ********************

def first_page_url(resource, page_size):
    """URL of the first page. Example: ('users', 2) -> 'https://graph.microsoft.com/v1.0/users?$top=2'."""
    return "%s/%s?$top=%d" % (GRAPH_ROOT, resource, page_size)


def fetch_all_pages(first_url, get_json, max_pages=10000):
    """Every page of a Graph collection, in order, as a list of record lists.

    Follows @odata.nextLink until a page has none. Stops with an error when a link repeats (the service would
    loop) or when max_pages is reached.
    Example: page 1 has 2 records and a nextLink, page 2 has 1 record and none -> [[r1, r2], [r3]].
    """
    pages, seen, url = [], set(), first_url
    while url:
        if url in seen:
            raise RuntimeError("Graph paging repeats a link: %s" % url)
        if len(pages) >= max_pages:
            raise RuntimeError("Graph paging passed %d pages" % max_pages)
        seen.add(url)
        body = get_json(url)
        pages.append(body.get("value", []))
        url = body.get(NEXT_LINK)
    return pages


def column_name(path):
    """A Delta-safe column name. Example: 'onPremisesExtensionAttributes.extensionAttribute1'
    -> 'onPremisesExtensionAttributes_extensionAttribute1'."""
    return re.sub(r"[^A-Za-z0-9_]", "_", path)


def to_text(value):
    """Bronze keeps text only. None -> ''; True -> 'true'; lists -> JSON text; numbers -> str."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, dict)):
        return json.dumps(value, sort_keys=True)
    return str(value)


def flatten_record(record, prefix=""):
    """One JSON record -> one flat dict of text. Nested objects become prefix_name columns; lists stay JSON
    text; '@odata.*' annotations are dropped.

    Example: {"id": "1", "@odata.type": "#user", "ext": {"a": "x"}, "tags": ["p", "q"]}
    -> {"id": "1", "ext_a": "x", "tags": '["p", "q"]'}.
    """
    row = {}
    for key, value in record.items():
        if key.startswith("@odata"):
            continue
        name = column_name(prefix + key)
        if isinstance(value, dict):
            row.update(flatten_record(value, prefix=name + "_"))
        else:
            row[name] = to_text(value)
    return row

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# MARKDOWN ********************

# ## One tenant, end to end (without Spark)

# CELL ********************

def check_tenant_code(tenant_id):
    """Only short lowercase codes, so the replaceWhere condition can never be widened. 'contoso' passes."""
    if not TENANT_CODE.match(tenant_id or ""):
        raise ValueError("tenant_id %r is not a tenant code (lowercase letters, digits, _)" % tenant_id)
    return tenant_id


def stamp_rows(records, tenant_id, resource, page_no):
    """Flatten the records of one page and stamp the tenant, the resource and the page number on each row."""
    rows = []
    for record in records:
        row = flatten_record(record)
        row["tenant_id"] = tenant_id
        row["_resource"] = resource
        row["_page_no"] = str(page_no)
        rows.append(row)
    return rows


def ingest_tenant(tenant_id, resource, get_json, page_size=100):
    """Every row of one Graph resource for one tenant. get_json(url) returns one parsed page."""
    check_tenant_code(tenant_id)
    rows = []
    pages = fetch_all_pages(first_page_url(resource, page_size), get_json)
    for page_no, records in enumerate(pages, start=1):
        rows.extend(stamp_rows(records, tenant_id, resource, page_no))
    return rows


def assert_single_tenant(rows, tenant_id):
    """Fail before any write if a row carries no tenant or another tenant."""
    others = sorted(set(row.get("tenant_id", "") for row in rows) - {tenant_id})
    if others:
        raise ValueError("rows of other tenants in the %s run: %s" % (tenant_id, others))


def bronze_columns(rows):
    """tenant_id first, then the other columns in name order (pages may differ: the union is kept)."""
    names = set()
    for row in rows:
        names.update(row.keys())
    return ["tenant_id"] + sorted(names - {"tenant_id"})


def rows_as_tuples(rows, columns):
    """Rows aligned on the columns; a column a record does not have is ''."""
    return [tuple(row.get(column, "") for column in columns) for row in rows]


def replace_condition(tenant_id):
    """The Delta replaceWhere condition of one tenant. Example: "tenant_id = 'contoso'"."""
    return "tenant_id = '%s'" % check_tenant_code(tenant_id)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# MARKDOWN ********************

# ## Token and write (Fabric only)

# CELL ********************

# fabric-only
def get_app_token(directory_id, app_id, app_key):
    """App-only token for Microsoft Graph in one tenant (client credentials flow)."""
    body = urllib.parse.urlencode({
        "grant_type": "client_credentials",
        "client_id": app_id,
        "client_secret": app_key,
        "scope": "https://graph.microsoft.com/.default",
    }).encode("utf-8")
    url = "https://login.microsoftonline.com/%s/oauth2/v2.0/token" % directory_id
    with urllib.request.urlopen(urllib.request.Request(url, data=body), timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))["access_token"]


app_key = notebookutils.credentials.getSecret(key_vault_url, secret_name)
token = get_app_token(directory_id, app_id, app_key)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# fabric-only
from pyspark.sql.types import StringType, StructField, StructType

rows = ingest_tenant(tenant_id, resource, lambda url: http_get_json(url, token), page_size=page_size)
assert_single_tenant(rows, tenant_id)

columns = bronze_columns(rows)
schema = StructType([StructField(name, StringType(), False) for name in columns])
frame = spark.createDataFrame(rows_as_tuples(rows, columns), schema)

(frame.write.format("delta")
    .mode("overwrite")
    .option("replaceWhere", replace_condition(tenant_id))
    .option("mergeSchema", "true")
    .partitionBy("tenant_id")
    .saveAsTable("graph_%s" % resource))

notebookutils.notebook.exit(json.dumps({"status": "ok", "tenant_id": tenant_id, "resource": resource, "rows": len(rows)}))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
