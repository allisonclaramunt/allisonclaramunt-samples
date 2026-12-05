"""Draw the diagrams of the synapse-to-fabric-migration project as SVG files (with tools/diagrams/svgkit.py).

    python projects/synapse-to-fabric-migration/diagrams/source/diagrams.py
    python tools/diagrams/render_png.py projects/synapse-to-fabric-migration/diagrams/*.svg

Writes, next to this folder:
    01_current_vs_target.svg        what each Synapse item becomes in Fabric, and which tool does the change
    02_migration_steps.svg          the steps of one wave, the parity decision and the rollback path
    03_tenant_scoped_ingestion.svg  one run of pl_ingest_graph per tenant, the single-tenant check, the scoped read
    04_data_model.svg               object by object: Synapse object, Fabric item, how it is converted; the Graph tables
    05_folder_map.svg               current/ -> migration/ -> target/, plus the Graph ingestion, data and tests folders
    06_tests.svg                    each test module, what it proves and which fake data it uses
    07_architecture.svg             what runs where in Fabric after the migration
    08_conversion_rules.svg         pipeline activities and notebook features: how each one converts
    09_tsql_and_parity.svg          the T-SQL rules with their rewrites, and how parity classifies differences

Colours, rules and checklist: tools/diagrams/README.md. No real ID appears here: only placeholders.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "tools" / "diagrams"))

from html import escape  # noqa: E402

from svgkit import FONT, STYLE, Svg  # noqa: E402

RED = "#c62828"
W = 1240


def note(s, y, lines):
    """A plain note line under the picture (left aligned)."""
    s.text(30, y, lines, size=12.5, anchor="start", color="#37474f")


# ---------------------------------------------------------------- helpers of the diagrams 04 to 09

def text_width(text, size, bold):
    """Rough width of a text in pixels, a little generous on purpose. Example: text_width("Copy", 12, True) -> 29."""
    return len(text) * size * (0.6 if bold else 0.55)


def check_fit(lines, width, height, size, name):
    """Print a warning when a text would leave its box, so the script says it before the eye does."""
    for line in lines:
        if text_width(line.lstrip("*"), size, line.startswith("*")) > width - 14:
            print("WARNING %s: line too wide: %s" % (name, line))
    if len(lines) * (size + 5) > height - 8:
        print("WARNING %s: too many lines for the height %s" % (name, height))


def badge(s, x, y, number):
    """The step number in a dark circle, on the top-left corner of a box or frame."""
    s.parts.append(f'<circle cx="{x + 3}" cy="{y + 3}" r="12" fill="#37474f" stroke="#ffffff" stroke-width="1.5"/>')
    s.parts.append(f'<text x="{x + 3}" y="{y + 7.5}" text-anchor="middle" font-family="{FONT}" font-size="12" '
                   f'font-weight="700" fill="#ffffff">{number}</text>')


def card(s, x, y, w, h, lines, kind="new", step=None, size=12):
    """A box whose first line is bold (the item's name); a line that starts with '*' is bold too.
    step = the execution-order number, drawn as a dark circle on the top-left corner."""
    s.box(x, y, w, h, [], kind=kind)
    color = STYLE[kind][2]
    check_fit(lines, w, h, size, lines[0])
    line_h = size + 5
    top = y + (h - len(lines) * line_h) / 2 + size - 1
    for i, line in enumerate(lines):
        bold = i == 0 or line.startswith("*")
        s.parts.append(
            f'<text x="{x + w / 2}" y="{top + i * line_h}" text-anchor="middle" font-family="{FONT}" '
            f'font-size="{size}" font-weight="{700 if bold else 400}" fill="{color}">{escape(line.lstrip("*"))}</text>')
    if step is not None:
        badge(s, x, y, step)
    return (x, y, w, h)


def red_arrow(s, points, label=None, label_at=None, label_anchor="middle"):
    """An arrow of a failure path: red line, red head, red label."""
    if not any('id="arrow_red"' in part for part in s.parts):
        s.parts.append('<defs><marker id="arrow_red" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" '
                       'markerHeight="8" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
                       f'fill="{RED}"/></marker></defs>')
    first = len(s.parts)
    s.arrow(points, label=label, label_at=label_at, color=RED, label_anchor=label_anchor)
    s.parts[first] = s.parts[first].replace("url(#arrow)", "url(#arrow_red)")


def table(s, x, y, col_widths, rows, name, size=12):
    """svgkit's table, after a check that every cell text fits. Returns the height."""
    for row in rows:
        for c, (cell, width) in enumerate(zip(row, col_widths)):
            for i, line in enumerate(cell if isinstance(cell, list) else [cell]):
                if text_width(line, size, c == 0 and i == 0) > width - 14:
                    print("WARNING %s: cell too wide: %s" % (name, line))
    return s.table(x, y, col_widths, rows, size=size)


def heading(s, x, y, text):
    """A bold section heading, left aligned."""
    s.text(x, y, [text], size=14, anchor="start", color="#263238", bold_first=True)


def finish(s, name, notes):
    """Write the note lines under the picture, the colour legend and the file."""
    y = s.h + 4
    for line in notes:
        note(s, y, [line])
        y += 19
    s.h = y - 6
    s.save(str(OUT / name), auto_legend=True)


# ---------------------------------------------------------------- 01 current vs target

def current_vs_target():
    s = Svg(W, 660, "01 - What each Synapse item becomes in Fabric")
    left_x, right_x, box_w, box_h = 40, 740, 460, 58
    s.container(20, 55, 500, 565, "Azure Synapse workspace (current/, the workload to migrate)")
    s.container(720, 55, 500, 565, "Fabric workspace in git format (target/)")
    rows = [
        (["pl_daily_sales", "parent: ExecutePipeline x2, SQL pool procedure"],
         ["pl_daily_sales.DataPipeline", "InvokePipeline x2, procedure on wh_sales"], "convert_pipeline.py"),
        (["pl_transform_tables", "ForEach over tables + SynapseNotebook"],
         ["pl_transform_tables.DataPipeline", "ForEach over tables + TridentNotebook"], "convert_pipeline.py"),
        (["pl_copy_erp_to_raw", "Copy Azure SQL to ADLS, through 2 datasets"],
         ["pl_copy_erp_to_raw.DataPipeline", "Copy with the datasets inlined"], "convert_pipeline.py"),
        (["nb_clean_erp_table, nb_build_sales_items", ".ipynb with mssparkutils and abfss:// paths"],
         ["nb_clean_erp_table, nb_build_sales_items", "notebook-content.py, notebookutils, OneLake"], "convert_notebook.py"),
        (["sp_medium", "Spark pool: Medium nodes, autoscale 3 to 6"],
         ["env_spark_medium", "Fabric environment with the session sizing"], "set by hand"),
        (["sqldw_sales", "dedicated pool: HASH, columnstore, MV, external table"],
         ["wh_sales", "Warehouse: tables, view, procedure; reads lh_silver"], "tsql_compat.py + rewrite"),
        (["ls_azure_sql_erp, ls_adls_lake", "linked services to Azure SQL and ADLS Gen2"],
         ["connections + OneLake shortcut", "shortcut lh_bronze/Files/raw over the raw container"], "created per stage"),
    ]
    y = 95
    for left, right, label in rows:
        s.box(left_x, y, box_w, box_h, left, kind="existing", size=12.5)
        s.box(right_x, y, box_w, box_h, right, kind="new", size=12.5)
        mid = y + box_h / 2
        s.arrow([(left_x + box_w, mid), (right_x - 2, mid)], label=label, label_at=((left_x + box_w + right_x) / 2, mid))
        y += 74
    note(s, 645, ["Same-workspace references use logicalIds; the IDs that differ per stage are placeholders bound by target/deploy/parameter.yml."])
    s.h = 660
    s.save(str(OUT / "01_current_vs_target.svg"), auto_legend=True)


# ---------------------------------------------------------------- 02 migration steps

def migration_steps():
    s = Svg(W, 650, "02 - Migration steps, wave by wave")
    w, h = 250, 76
    s.container(320, 62, 900, 386, "Repeated for each wave: 1 platform and tables, 2 ingestion and Spark, 3 serving SQL and orchestration")
    b1 = s.box(40, 110, w, h, ["1. Inventory", "inventory.py: complexity,", "target item and wave per object"], kind="new", size=12.5)
    b2 = s.box(345, 110, w, h, ["2. Convert", "convert_pipeline.py and", "convert_notebook.py"], kind="new", size=12.5)
    b3 = s.box(645, 110, w, h, ["3. Compatibility review", "tsql_compat.py, T-SQL rewritten,", "manual review lines fixed"], kind="new", size=12.5)
    b4 = s.box(945, 110, w, h, ["4. Deploy to DEV", "fabric-cicd with", "target/deploy/parameter.yml"], kind="new", size=12.5)
    b5 = s.box(945, 300, w, h, ["5. Parallel run and parity", "both systems run daily,", "parity.py on the extracts"], kind="new", size=12.5)
    s.decision(770, 338, 210, 100, ["Parity clean", "for 5 runs?"])
    b6 = s.box(345, 300, w, h, ["6. Cutover", "schedules move to Fabric,", "Synapse paused, not deleted"], kind="ok", size=12.5)
    rollback = s.box(345, 500, w, h, ["Rollback", "Fabric schedules off,", "Synapse schedules on again"], kind="error", size=12.5)
    synapse = s.box(40, 500, w, h, ["Synapse workspace", "the current system,", "kept until the wave exits"], kind="existing", size=12.5)

    row1 = 110 + h / 2
    s.arrow([(b1[0] + w, row1), (b2[0] - 2, row1)])
    s.arrow([(b2[0] + w, row1), (b3[0] - 2, row1)])
    s.arrow([(b3[0] + w, row1), (b4[0] - 2, row1)])
    s.arrow([(b4[0] + w / 2, 110 + h), (b5[0] + w / 2, 300 - 2)])
    row2 = 300 + h / 2
    s.arrow([(b5[0], row2), (770 + 105 + 2, row2)])
    s.arrow([(770 - 105, row2), (b6[0] + w + 2, row2)], label="yes", label_at=((770 - 105 + b6[0] + w) / 2, row2))
    s.arrow([(770, 338 - 50), (770, 110 + h + 2)], label="no: fix, redeploy", label_at=(780, 245), label_anchor="start")
    s.arrow([(b6[0] + w / 2, 300 + h), (b6[0] + w / 2, 500 - 2)], color=RED,
            label="problem after cutover", label_at=(b6[0] + w / 2 + 10, 470), label_anchor="start")
    s.arrow([(rollback[0], 500 + h / 2), (synapse[0] + w + 2, 500 + h / 2)], color=RED)
    s.arrow([(synapse[0] + w / 2, 500), (b1[0] + w / 2, 110 + h + 2)], label="scanned", label_at=(175, 340), label_anchor="start")
    note(s, 612, ["Numbers = execution order. Steps 2 to 6 run once per wave; the red rollback path stays open until the wave's exit criteria are met."])
    s.save(str(OUT / "02_migration_steps.svg"), auto_legend=True)


# ---------------------------------------------------------------- 03 tenant-scoped ingestion

def tenant_scoped_ingestion():
    s = Svg(W, 920, "03 - Multi-tenant Graph ingestion, scoped to one tenant per run")
    cx, w, h = 60, 330, 62
    s.container(30, 60, 730, 650, "pl_ingest_graph (daily)")
    s.container(45, 190, 700, 505, "For each tenant, 4 in parallel: nb_ingest_graph, one tenant per run", title_x=245)
    b1 = s.box(cx, 100, w, h, ["1. Lookup active tenants", "meta.graph_tenant: contoso, fabrikam"], kind="new", size=12.5)
    b2 = s.box(cx, 235, w, h, ["2. Get the app token", "app key from the tenant's Key Vault secret"], kind="new", size=12.5)
    b3 = s.box(cx, 330, w, h, ["3. Read every page", "follow @odata.nextLink to the last page"], kind="new", size=12.5)
    b4 = s.box(cx, 425, w, h, ["4. Flatten and stamp", "JSON to text columns, tenant_id on each row"], kind="new", size=12.5)
    s.decision(cx + w / 2, 560, 250, 84, ["5. Only this", "tenant's rows?"])
    stop = s.box(470, 529, 260, h, ["Stop before the write", "the run fails, Bronze is untouched"], kind="error", size=12.5)
    b6 = s.box(cx, 625, w, h, ["6. Replace this tenant's rows", "replaceWhere tenant_id = '<tenant>'"], kind="new", size=12.5)

    meta = s.db(840, 92, 330, 80, ["sqldb_meta", "meta.graph_tenant (one row per tenant)"], kind="new", size=12.5)
    vault = s.box(840, 235, 330, h, ["Key Vault", "one app key secret per tenant"], kind="existing", size=12.5)
    graph = s.box(840, 330, 330, h, ["Microsoft Graph", "/v1.0/users of Contoso or Fabrikam"], kind="existing", size=12.5)
    bronze = s.db(840, 610, 330, 84, ["lh_bronze.graph_users", "all tenants, partitioned by tenant_id"], kind="changed", size=12.5)
    b7 = s.box(800, 745, 410, h, ["7. Read through dbo.v_graph_users", "or tenant_scope.py: granted tenants only"], kind="ok", size=12.5)
    refused = s.box(800, 845, 410, h, ["Another tenant asked for", "no rows from the view, CrossTenantError in Python"], kind="error", size=12.5)

    right = cx + w
    s.arrow([(meta[0], 132), (right + 2, 131)], label="active rows", label_at=(600, 131))
    s.arrow([(b1[0] + w / 2, 100 + h), (b2[0] + w / 2, 235 - 2)])
    s.arrow([(vault[0], 266), (right + 2, 266)], label="app key", label_at=(600, 266))
    s.arrow([(b2[0] + w / 2, 235 + h), (b3[0] + w / 2, 330 - 2)])
    s.arrow([(graph[0], 361), (right + 2, 361)], label="JSON pages", label_at=(600, 361))
    s.arrow([(b3[0] + w / 2, 330 + h), (b4[0] + w / 2, 425 - 2)])
    s.arrow([(b4[0] + w / 2, 425 + h), (b4[0] + w / 2, 560 - 42 - 2)])
    s.arrow([(cx + w / 2 + 125, 560), (stop[0] - 2, 560)], label="no", label_at=(445, 560), color=RED)
    s.arrow([(cx + w / 2, 560 + 42), (cx + w / 2, 625 - 2)], label="yes", label_at=(cx + w / 2 + 10, 616), label_anchor="start")
    s.arrow([(right, 656), (bronze[0] - 2, 656)], label="Delta write", label_at=(600, 656))
    s.arrow([(bronze[0] + 165, 610 + 84), (bronze[0] + 165, 745 - 2)])
    s.arrow([(1005, 745 + h), (1005, 845 - 2)], color=RED, label="other tenant", label_at=(1015, 828), label_anchor="start")
    note(s, 742, ["Numbers = execution order of one tenant's run."])
    note(s, 762, ["Every run holds one tenant's token,"])
    note(s, 782, ["rows and write; readers see only the"])
    note(s, 802, ["tenants granted to them."])
    s.save(str(OUT / "03_tenant_scoped_ingestion.svg"), auto_legend=True)


# ---------------------------------------------------------------- 04 data model

def data_model():
    s = Svg(W, 1700, "04 - Data model: what each Synapse object becomes, and the Graph tables keyed by tenant_id")
    heading(s, 30, 68, "A. Object by object (migration/inventory.csv; the target names come from migration/mapping.json)")
    widths = [215, 165, 380, 330, 90]
    head = ["Synapse object", "Type", "Fabric item", "How it is converted", "Complexity"]
    waves = [
        ("Wave 1: platform and table structures", [
            ["<workspaceName>", "workspace", "Fabric workspaces DEV / QA / PROD",
             ["by hand: one workspace per stage,", "connected to git; no publish branch"], "Low"],
            ["sqldw_sales", "dedicated SQL pool", "Warehouse wh_sales",
             ["by hand: data reloaded, T-SQL", "rewritten (the SQL rows below)"], "Medium"],
            ["sp_medium", "Spark pool", "environment env_spark_medium", "by hand: node size and autoscale", "Low"],
            ["ls_azure_sql_erp", ["linked service", "(AzureSqlDatabase)"], "connection <conn-azure-sql-erp>",
             ["automatic placeholder in the items;", "the connection is created per stage"], "Low"],
            ["ls_adls_lake", ["linked service", "(AzureBlobFS)"],
             ["connection <conn-adls-lake> + OneLake", "shortcut lh_bronze/Files/raw"],
             ["the same; notebooks read the", "container through the shortcut"], "Low"],
            [["eds_raw,", "eff_parquet"], ["external data source,", "external file format"],
             ["not needed: the lh_bronze shortcut points to", "the same container; lakehouse tables are Delta"],
             "manual: dropped (tsql_compat)", "High"],
            ["ext.kna1", "external table", ["lh_silver.dbo.kna1 (Delta, from nb_clean_erp_table),",
                                            "read by a cross-database query"], "manual: replaced (tsql_compat)", "High"],
            ["stg.sales_items", "table", ["lh_silver.dbo.sales_items (Delta, from",
                                          "nb_build_sales_items), cross-database query"],
             "manual: replaced (tsql_compat)", "Medium"],
            [["dbo.dim_customer,", "dbo.fact_sales,", "dbo.load_log"], "tables", "wh_sales.dbo.<the same name>",
             ["manual rewrite: options removed,", "types swapped (tsql_compat)"], "Medium"],
        ]),
        ("Wave 2: ingestion and Spark", [
            [["ds_erp_sql_table,", "ds_raw_parquet"], "datasets", "inlined in pl_copy_erp_to_raw",
             ["automatic: Fabric pipelines have", "no datasets"], "Low"],
            ["pl_copy_erp_to_raw", "pipeline", "pl_copy_erp_to_raw.DataPipeline", "automatic: Copy", "Low"],
            ["pl_transform_tables", "pipeline", "pl_transform_tables.DataPipeline",
             ["automatic, then review: the session", "sizing moves to env_spark_medium"], "Medium"],
            ["nb_clean_erp_table", "notebook", "nb_clean_erp_table.Notebook",
             ["automatic: notebookutils, OneLake", "paths, default lakehouse lh_silver"], "Low"],
            ["nb_build_sales_items", "notebook", "nb_build_sales_items.Notebook",
             ["automatic, then review: %%configure", "and the synapsesql write"], "High"],
        ]),
        ("Wave 3: serving SQL and the orchestrating pipeline (cut over last)", [
            ["pl_daily_sales", "pipeline", "pl_daily_sales.DataPipeline",
             ["automatic, then review: the procedure", "now runs on wh_sales"], "Medium"],
            ["dbo.mv_customer_sales", "materialized view", "wh_sales.dbo.v_customer_sales (plain view)",
             "manual rewrite (tsql_compat)", "High"],
            ["dbo.usp_load_fact_sales", "procedure", "wh_sales.dbo.usp_load_fact_sales", "manual rewrite (tsql_compat)",
             "High"],
        ]),
    ]
    y = 90
    for label, rows in waves:
        s.text(30, y + 12, [label], size=12.5, anchor="start", color="#455a64", bold_first=True)
        y += 22 + table(s, 30, y + 20, widths, [head] + rows, label) + 14

    # B. Graph ingestion tables
    y += 20
    heading(s, 30, y, "B. Graph ingestion tables: every row carries its tenant_id")
    yb = y + 20
    tenant = [["meta.graph_tenant", "sqldb_meta: one row per tenant"],
              ["tenant_id", "key; the short code stamped on every row: contoso"],
              ["tenant_name", "Contoso, Fabrikam, Northwind"],
              ["directory_id", "Entra directory (tenant) id: a placeholder"],
              ["app_id", "client id of the app registration: a placeholder"],
              ["secret_name", "Key Vault secret with the app key (never the key)"],
              ["is_active", "1 = loaded daily; northwind is 0 (not yet)"]]
    users = [["lh_bronze.graph_users", "every tenant in one Delta table"],
             ["tenant_id", "first column; stamped on every row"],
             ["_resource", "users"],
             ["_page_no", "the page the row came from"],
             [["id, displayName, mailNickname,", "jobTitle, department, accountEnabled"],
              ["Graph fields, every value as text;", "lists as JSON text, @odata.* dropped"]],
             [["onPremisesExtensionAttributes_", "extensionAttribute1"], "a nested object becomes parent_child"],
             ["write", "replaceWhere tenant_id = '<tenant>'"]]
    h_tenant = table(s, 30, yb, [190, 350], tenant, "graph_tenant")
    h_users = table(s, 670, yb, [270, 270], users, "graph_users")
    s.arrow([(570, yb + 66), (668, yb + 66)], label=["one run per", "active tenant"], label_at=(619, yb + 40))
    yc = yb + max(h_tenant, h_users) + 50
    access = [["dbo.tenant_access", "lh_bronze; kept by the platform team"],
              ["user_principal", "the reader, as SUSER_SNAME() returns it"],
              ["tenant_id", "a tenant granted to that reader"],
              ["granted_at", "when the grant was given"]]
    view = [["dbo.v_graph_users", "lh_bronze view: the only door"],
            [["tenant_id, id, displayName,", "mailNickname, jobTitle,", "department, accountEnabled"],
             "from graph_users, as they are"],
            ["plant_code", ["the extension attribute above,", "renamed"]],
            ["_page_no", "from graph_users"],
            ["filter", ["a row only when tenant_access grants", "the caller its tenant"]],
            ["rights", ["readers: SELECT on the view;", "DENY on both tables"]]]
    h_access = table(s, 30, yc, [190, 350], access, "tenant_access")
    h_view = table(s, 670, yc, [270, 270], view, "v_graph_users")
    s.arrow([(570, yc + 66), (668, yc + 66)], label=["grants of", "the caller"], label_at=(619, yc + 40))
    s.arrow([(1150, yb + h_users), (1150, yc - 2)], label="read by the view", label_at=(1142, yb + h_users + 29),
            label_anchor="end")
    s.h = yc + max(h_access, h_view) + 22
    finish(s, "04_data_model.svg", [
        "A: one row per object of the Synapse export, by wave. Automatic = the converters write it; manual = a person "
        "rewrites it, guided by tsql_compat.py or the review lists.",
        "B: the tables of the Graph ingestion (graph-ingestion/sql). The ids are all-zero placeholders; the app key "
        "itself is never stored."])


# ---------------------------------------------------------------- 05 folder map

def folder_map():
    s = Svg(W, 960, "05 - Folder map: current/ is read by migration/, which writes target/")
    rows_y = [110, 190, 270, 350, 430, 510]
    h = 66
    s.container(25, 70, 320, rows_y[3] + h + 15 - 70, "current/ : the Synapse export to migrate")
    s.container(405, 70, 380, rows_y[5] + h + 15 - 70, "migration/ : the tools and what they write")
    s.container(845, 150, 370, rows_y[4] + h + 15 - 150, "target/ : what Fabric gets")
    current = [["arm/synapse_workspace.json", "ARM: workspace, SQL pool, Spark pool,", "linked services; stage values"],
               ["pipelines/ and datasets/", "3 Synapse pipelines; the 2 datasets", "their Copy activity uses"],
               ["notebooks/", "2 .ipynb with mssparkutils, abfss://,", "%%configure, %%sql, synapsesql"],
               ["sqlpool/", "4 T-SQL scripts: external objects,", "tables, materialized view, procedure"]]
    for i, lines in enumerate(current):
        card(s, 40, rows_y[i], 290, h, lines, kind="existing")
    tools = [(["inventory.py", "reads all of current/; writes inventory.csv:", "complexity, target and wave per object"], 1),
             (["convert_pipeline.py", "writes the Fabric pipelines and", "review_pipelines.csv"], 2),
             (["convert_notebook.py", "writes the Fabric notebooks and", "review_notebooks.csv"], 2),
             (["tsql_compat.py", "41 findings on current/sqlpool,", "none on target/warehouse"], 3)]
    for i, (lines, step) in enumerate(tools):
        card(s, 420, rows_y[i], 350, h, lines, step=step)
        s.arrow([(330, rows_y[i] + h / 2), (418, rows_y[i] + h / 2)])
    card(s, 420, rows_y[4], 170, h, ["mapping.json", "Synapse name ->", "Fabric name"])
    card(s, 600, rows_y[4], 170, h, ["migration_plan.md", "waves, cutover,", "rollback, risks"])
    card(s, 420, rows_y[5], 350, h, ["parity.py", "old vs new extracts: OK or DIFFERENT;", "exit code 1 on a difference"],
         step=5)
    target = [(["fabric/*.DataPipeline", "3 pipelines: the converter output,", "unchanged"], None),
              (["fabric/*.Notebook", "2 notebooks: the converter output,", "unchanged"], None),
              (["warehouse/", "T-SQL rewritten by hand for wh_sales:", "tables, a plain view, the procedure"], 3),
              (["deploy/parameter.yml", "fabric-cicd find/replace: ids,", "connections, Key Vault URL per stage"], 4)]
    for i, (lines, step) in enumerate(target):
        card(s, 860, rows_y[i + 1], 340, h, lines, kind="ok", step=step)
    s.arrow([(770, rows_y[1] + h / 2), (858, rows_y[1] + h / 2)])
    s.arrow([(770, rows_y[2] + h / 2), (858, rows_y[2] + h / 2)])
    s.arrow([(770, rows_y[3] + h / 2), (858, rows_y[3] + h / 2)], dashed=True)

    # Second half: Graph ingestion, fake data, tests
    s.container(25, 620, 320, 290, "graph-ingestion/ : the second half")
    graph = [["fabric/", "pl_ingest_graph and", "nb_ingest_graph"],
             ["sql/", "meta.graph_tenant; the view", "dbo.v_graph_users"],
             ["tenant_scope.py", "one granted tenant per read;", "else CrossTenantError"]]
    for i, lines in enumerate(graph):
        card(s, 40, 655 + i * 80, 290, h, lines)
    s.container(405, 620, 380, 130, "data/ : fake data", title_x=610)
    card(s, 420, 655, 170, 80, ["parity/", "old/ and new/ extracts:", "fact_sales and", "dim_customer"], kind="existing")
    card(s, 600, 655, 170, 80, ["graph/", "fake Graph users", "pages: 2 Contoso,", "1 Fabrikam"], kind="existing")
    s.arrow([(505, 655), (505, rows_y[5] + h + 2)])
    card(s, 860, 655, 340, h, ["tests/", "pytest, pure Python: 7 modules", "(diagram 06)"])
    card(s, 860, 735, 340, h, ["diagrams/", "these pictures and", "source/diagrams.py"])
    s.h = 930
    finish(s, "05_folder_map.svg", [
        "Numbers in dark circles = the step of diagram 02 a file serves, in execution order: 1 inventory, 2 convert, "
        "3 compatibility review, 4 deploy, 5 parity.",
        "Dashed frames = folders. Solid arrow = a tool reads or writes it; dashed arrow = done by hand from the tool's "
        "findings. mapping.json is read by steps 1 to 3."])


# ---------------------------------------------------------------- 06 tests

def tests():
    s = Svg(W, 1100, "06 - Tests: each module, what it proves and the fake data it uses")
    s.text(195, 70, ["Fake data or fixture"], size=13, bold_first=True)
    s.text(565, 70, ["Test module (tests/)"], size=13, bold_first=True)
    s.text(985, 70, ["What it proves"], size=13, bold_first=True)
    rows = [
        (["current/ and mapping.json", "the whole Synapse export; the", "committed migration/inventory.csv"],
         ["test_mig_inventory.py", "inventory.py"],
         ["Every object listed once, graded the same way", "the expected type, complexity and wave; reasons",
          "name what drives the complexity; targets come", "from the mapping; the committed CSV is current"]),
        (["current/pipelines and datasets", "plus edited copies in the test: an", "unknown activity, an unmapped child,",
          "an unresolved dataset"],
         ["test_mig_convert_pipeline.py", "convert_pipeline.py"],
         ["Each activity type converts as diagram 08 says", "SynapseNotebook, ExecutePipeline, SQL pool",
          "procedure and Copy; review lines; target/fabric", "equals the output and passes check_item"]),
        (["current/notebooks", "plus tiny notebooks built in the", "test with ipynb()"],
         ["test_mig_convert_notebook.py", "convert_notebook.py"],
         ["Each notebook feature converts or is flagged", "cell kinds, notebookutils, OneLake paths,",
          "# fabric-only tags, magics; Synapse-only APIs", "flagged; target notebooks equal the output"]),
        (["current/sqlpool, target/warehouse", "plus small SQL texts in the test"],
         ["test_mig_tsql_compat.py", "tsql_compat.py"],
         ["Every planted pool feature is flagged", "with a rewrite and the right line; comments,",
          "strings and look-alike names are ignored;", "target/warehouse has no finding"]),
        (["data/parity/old and new", "fact_sales and dim_customer with one", "planted difference; small rows",
          "built in the test"],
         ["test_mig_parity.py", "parity.py"],
         ["Only the planted difference counts", "net_value of order 4500000107 item 000020;",
          "format, row order and surrogate keys do not", "count; each kind is classified; exit codes"]),
        (["data/graph, served by GraphStub", "a stub get_json(url) per tenant;", "the local cells of nb_ingest_graph"],
         ["test_mig_graph_ingestion.py", "nb_ingest_graph"],
         ["Paging, flattening, one tenant per write", "follows nextLink, stops on loops and at the page",
          "limit; every row carries its tenant; a foreign row", "stops the write; the replace condition takes",
          "tenant codes only; retry on 429, not on a 4xx"]),
        (["grants and rows built in the test", "analyst.one: contoso;", "analyst.two: contoso, fabrikam;",
          "the view's SQL text"],
         ["test_mig_tenant_scope.py", "tenant_scope.py and the view"],
         ["A read returns one granted tenant only", "one tenant per query, as a parameter; a cross-",
          "tenant read raises CrossTenantError; identifiers", "cannot carry SQL; the view filters on the caller"]),
    ]
    y = 90
    for fixture, module, proves in rows:
        card(s, 30, y, 330, 104, fixture, kind="existing")
        card(s, 420, y, 290, 104, module)
        card(s, 770, y, 440, 104, proves, kind="ok")
        s.arrow([(360, y + 52), (418, y + 52)])
        s.arrow([(710, y + 52), (768, y + 52)])
        y += 122
    s.text(30, y + 14, ["Run from the repository root (Python 3.8 venv with pytest; pure Python, no Spark session):"],
           size=12.5, anchor="start", color="#37474f", bold_first=True)
    s.text(30, y + 36, [".venv\\Scripts\\python -m pytest projects/synapse-to-fabric-migration/tests tools/test_fabric_items.py"],
           size=12.5, anchor="start", color="#37474f")
    s.h = y + 62
    finish(s, "06_tests.svg", ["Each row: the fake data on the left is what the test module in the middle reads; the "
                               "right box is what the module proves. check_item comes from tools/fabric_items.py."])


# ---------------------------------------------------------------- 07 architecture

def architecture():
    s = Svg(W, 880, "07 - Architecture after the migration: what runs where in Fabric")
    # Sources
    card(s, 30, 189, 210, 76, ["ERP database", "Azure SQL, through", "<conn-azure-sql-erp>"], kind="existing")
    # pl_daily_sales and its two children
    s.container(280, 60, 510, 500, "pl_daily_sales (daily; the parent pipeline)")
    card(s, 300, 95, 470, 46, ["Set run date", "SetVariable: run_date (today when the parameter is empty)"], step=1)
    s.container(300, 160, 470, 104, "For each ERP table: InvokePipeline pl_copy_erp_to_raw")
    card(s, 320, 200, 430, 54, ["Copy table to raw", "Copy: ERP table to Parquet, one folder per table and run date"],
         step=2)
    s.container(300, 280, 470, 175, "Transform tables: InvokePipeline pl_transform_tables")
    card(s, 320, 322, 430, 54, ["nb_clean_erp_table", "for each table: trim text, one row per key, lineage columns"],
         step=3)
    card(s, 320, 390, 430, 54, ["nb_build_sales_items", "joins vbak, vbap and kna1 into one row per sales item"], step=4)
    card(s, 300, 470, 470, 66, ["Load fact sales", "stored procedure dbo.usp_load_fact_sales on wh_sales:",
                                "adds new customers, replaces the fact rows, writes a log row"], step=5)
    s.arrow([(740, 141), (740, 198)])
    s.arrow([(740, 254), (740, 320)])
    s.arrow([(740, 376), (740, 388)])
    s.arrow([(740, 444), (740, 468)])
    s.arrow([(240, 227), (318, 227)])
    # Storage
    s.db(840, 184, 370, 86, ["lh_bronze", "Files/raw: a OneLake shortcut", "over the ADLS raw container"], kind="changed",
         size=12)
    s.db(840, 295, 370, 135, ["lh_silver", "dbo.kna1, dbo.vbak, dbo.vbap", "from nb_clean_erp_table;", "dbo.sales_items",
                              "from nb_build_sales_items"], kind="changed", size=12)
    s.db(840, 465, 370, 90, ["wh_sales (Warehouse)", "dim_customer, fact_sales, load_log;", "view v_customer_sales"],
         kind="changed", size=12)
    s.arrow([(750, 227), (838, 227)])
    s.arrow([(840, 255), (815, 255), (815, 340), (752, 340)])
    s.arrow([(750, 360), (838, 360)])
    s.arrow([(750, 417), (838, 417)])
    s.arrow([(770, 503), (838, 503)])
    s.arrow([(1025, 430), (1025, 463)], label="cross-database query", label_at=(1035, 452), label_anchor="start")

    # The Graph ingestion
    s.db(30, 632, 210, 80, ["sqldb_meta", "meta.graph_tenant"], kind="existing", size=12)
    card(s, 30, 730, 210, 56, ["Microsoft Graph", "/v1.0/users per tenant"], kind="existing")
    card(s, 30, 800, 210, 56, ["Key Vault", "one app key per tenant"], kind="existing")
    s.container(280, 600, 510, 270, "pl_ingest_graph (daily; its steps: diagram 03)")
    card(s, 300, 640, 190, 64, ["Lookup active tenants", "meta.graph_tenant"])
    s.container(515, 625, 255, 230, "For each tenant, 4 in parallel")
    card(s, 535, 660, 215, 140, ["nb_ingest_graph", "token from Key Vault;", "every page of /users;",
                                 "tenant_id on every row;", "replace this tenant's rows"])
    s.arrow([(240, 672), (298, 672)])
    s.arrow([(490, 672), (533, 672)])
    s.arrow([(240, 758), (533, 758)], label="JSON pages", label_at=(390, 752))
    s.arrow([(240, 828), (642, 828), (642, 802)], label="app key", label_at=(390, 822))
    s.db(840, 650, 370, 80, ["lh_bronze.graph_users", "all tenants; tenant_id on every row"], kind="changed", size=12)
    card(s, 840, 770, 370, 60, ["dbo.v_graph_users", "readers see their granted tenants only"], kind="ok")
    s.arrow([(750, 690), (838, 690)])
    s.arrow([(1025, 730), (1025, 768)])
    s.h = 890
    finish(s, "07_architecture.svg", [
        "Numbers in dark circles = the execution order of one pl_daily_sales run. Dashed frames = what each pipeline runs "
        "(a frame inside a frame = a child pipeline or a ForEach).",
        "Every arrow is a read or a write. The IDs that differ per stage are placeholders, bound by "
        "target/deploy/parameter.yml."])


# ---------------------------------------------------------------- 08 conversion rules

def conversion_rules():
    s = Svg(W, 1500, "08 - How pipelines and notebooks convert, and what is left for a person")
    heading(s, 30, 68, "A. Pipeline activities (migration/convert_pipeline.py)")
    activities = [["Synapse activity", "Fabric activity", "What the converter does", "Manual review line"],
                  ["SynapseNotebook", "TridentNotebook",
                   ["notebookId = the notebook's logicalId, workspaceId", "all zeros, parameters kept; the pool reference",
                    "is dropped"],
                   ["explicit session sizing (Medium);", "notebook not in the mapping: Fail", "placeholder (High)"]],
                  ["ExecutePipeline", ["InvokePipeline", "(InvokeFabricPipeline)"],
                   ["pipelineId = the child's logicalId; connection", "placeholder <conn-pipeline-invoke>"],
                   ["child not in the mapping: Fail", "placeholder (High)"]],
                  ["SqlPoolStoredProcedure", "SqlServerStoredProcedure",
                   ["runs on the Warehouse of the mapping (wh_sales),", "with artifactId and endpoint placeholders"],
                   ["always (Medium): deploy the", "rewritten procedure first;", "no target Warehouse: Fail (High)"]],
                  ["Copy", "Copy",
                   ["the datasets are inlined (Fabric pipelines have none);", "each linked service becomes a connection",
                    "placeholder"],
                   ["staging used; a dataset or", "connection not resolved: Fail"]],
                  [["ForEach, IfCondition,", "Until, Switch"], "the same", "inner activities converted by the same rules",
                   "-"],
                  [["Lookup, SetVariable,", "AppendVariable, Filter, Wait,", "Fail, Script, WebActivity,",
                    "GetMetadata, Delete,", "SqlServerStoredProcedure"], "the same", "copied as they are", "-"],
                  ["any other type", "Fail",
                   ["same name and dependencies: the pipeline imports,", "and a run stops loudly at that point"],
                   ["always (High): rebuild it, e.g. a", "data flow as a notebook or", "Dataflow Gen2"]]]
    y = 85 + table(s, 30, 85, [250, 220, 440, 270], activities, "activities")

    heading(s, 30, y + 40, "B. Notebook features (migration/convert_notebook.py)")
    features = [["Synapse notebook feature", "Fabric notebook", "Manual review line"],
                ["mssparkutils", "notebookutils; the import line goes (built into Fabric)", "-"],
                ["abfss:// data-lake roots", "OneLake roots from the paths of mapping.json",
                 "a data-lake path not in the mapping"],
                ["%%sql, %%spark, %%sparkr cells", "Spark SQL, Scala, R cells (# MAGIC lines)", "-"],
                ["%%pyspark", "dropped: Python is the default", "-"],
                ["%%configure, %run, %pip", "kept", "listed for review"],
                ["%%csharp and unknown magics", "kept as # MAGIC comments", "listed: Fabric has no .NET for Spark"],
                [["synapsesql connector, getSecret with", "a linked service, TokenLibrary"],
                 "kept, with a # MANUAL REVIEW: comment above the cell", "listed for review (High)"],
                ["Spark pool settings (a365ComputeOptions)", "dropped; the default lakehouse lh_silver is set", "-"],
                [["cells that touch Fabric (spark.,", "notebookutils, OneLake paths)"],
                 ["start with # fabric-only, so the local test", "loader skips them"], "-"]]
    y2 = y + 57
    y = y2 + table(s, 30, y2, [330, 450, 400], features, "features")

    heading(s, 30, y + 40, "C. For this workload: the 4 review lines (review_pipelines.csv, review_notebooks.csv)")
    lines = [["Item", "Activity or cell", "Effort", "Action"],
             ["pl_daily_sales", "Load fact sales", "Medium",
              "deploy the rewritten procedure (target/warehouse) before the first run; check its parameters"],
             ["pl_transform_tables", "Clean table", "Medium",
              "put the session sizing in the Fabric environment env_spark_medium"],
             ["nb_build_sales_items", "cell 2: %%configure", "Medium",
              "check the sizes against the Fabric capacity, or move them to the environment"],
             ["nb_build_sales_items", "cell 7: synapsesql", "High",
              "remove the write: wh_sales reads lh_silver.dbo.<table> by a cross-database query"]]
    y3 = y + 57
    s.h = y3 + table(s, 30, y3, [210, 200, 80, 690], lines, "review lines") + 22
    finish(s, "08_conversion_rules.svg", [
        "target/fabric is the raw converter output, and the tests check that it stays so; the review lines are fixed by "
        "a person in a second commit.",
        "A Fail placeholder keeps the activity's name and dependencies, so the pipeline still imports."])


# ---------------------------------------------------------------- 09 T-SQL rules and parity

def tsql_and_parity():
    s = Svg(W, 1700, "09 - T-SQL compatibility rules with their rewrites, and how parity classifies differences")
    heading(s, 30, 68, "A. tsql_compat.py: dedicated-pool T-SQL that Fabric Warehouse does not support or handles differently")
    rules = [["Rule", "Synapse T-SQL", "In Fabric", "Rewrite (the suggestion tsql_compat.py prints)", "Effort",
              "Found"],
             ["distribution", ["DISTRIBUTION = HASH(...),", "ROUND_ROBIN, REPLICATE"], "not supported",
              ["remove the option: Fabric Warehouse distributes", "the data itself"], "Medium", "6"],
             ["clustered_columnstore", "CLUSTERED COLUMNSTORE INDEX", "not supported",
              ["remove it: every table is stored as columnar", "Delta Parquet already"], "Medium", "2"],
             ["heap_or_clustered_index", "HEAP, CLUSTERED INDEX (...)", "not supported",
              "remove it: there is no index choice", "Medium", "3"],
             ["table_partition", "PARTITION (col RANGE ...)", "not supported",
              ["remove the clause; filter on the column instead", "(files are pruned on statistics)"], "Medium", "0"],
             ["materialized_view", "CREATE / ALTER MATERIALIZED VIEW", "not supported",
              ["a plain view, or a table the load procedure", "refreshes; drop the REBUILD step"], "High", "2"],
             ["identity", "IDENTITY(seed, increment)", ["handled", "differently"],
              ["no seed or increment, BIGINT only, no consecutive", "values: BIGINT IDENTITY, or the key built in the",
               "load (current MAX + ROW_NUMBER())"], "Medium", "1"],
             ["external_object", ["CREATE EXTERNAL TABLE / DATA", "SOURCE / FILE FORMAT"], "not supported",
              ["land the files in a lakehouse (a OneLake shortcut", "over the container); read the Delta table by a",
               "cross-database query, e.g. lh_silver.dbo.kna1"], "High", "3"],
             ["rename_object", "RENAME OBJECT", ["handled", "differently"],
              ["sp_rename, or replace the rows with DELETE +", "INSERT in one transaction"], "Medium", "0"],
             ["pdw_dmv", "sys.dm_pdw_* views", "not supported",
              ["the queryinsights views (exec_requests_history),", "or log the row count directly"], "Medium", "1"],
             ["workload_management", "CREATE WORKLOAD GROUP / CLASSIFIER", "not supported",
              ["remove: the capacity isolates the workloads;", "size or split capacities instead"], "High", "0"],
             ["unicode_text_type", "NCHAR, NVARCHAR, NTEXT", "not supported",
              ["VARCHAR / CHAR with the same length: text is", "stored as UTF-8"], "Medium", "18"],
             ["datetime_type", "DATETIME, SMALLDATETIME", "not supported", "DATETIME2(6)", "Medium", "4"],
             ["money_type", "MONEY, SMALLMONEY", "not supported", "DECIMAL(19,4)", "Medium", "1"],
             ["tinyint_type", "TINYINT", "not supported", "SMALLINT", "Medium", "0"],
             ["Total", "", "", "comments, strings and look-alike names are not code", "",
              ["41 in current/", "0 in target/"]]]
    y = 85 + table(s, 30, 85, [190, 250, 110, 450, 70, 110], rules, "tsql rules")

    heading(s, 30, y + 42, "B. parity.py: old (Synapse) and new (Fabric) extracts of one table")
    y1 = y + 70
    s.db(30, y1, 200, 64, ["data/parity/old", "Synapse extracts"], kind="existing", size=12)
    s.db(30, y1 + 80, 200, 64, ["data/parity/new", "Fabric extracts"], kind="existing", size=12)
    card(s, 280, y1 + 10, 300, 124, ["Normalize values", "84.3000 = 84.3; a midnight time = the date;",
                                     "outer blanks ignored; codes keep their", "leading zeros; surrogate keys and load",
                                     "times are left out"], step=1)
    card(s, 630, y1 + 10, 270, 124, ["Table checks", "row counts; a checksum of all rows",
                                     "(row order does not count); the sum", "of every numeric column per group",
                                     "(net_value per customer)"], step=2)
    card(s, 950, y1 + 10, 260, 124, ["Row by row on the key", "fact_sales: order_id + item_no;",
                                     "dim_customer: customer_id"], step=3)
    s.arrow([(230, y1 + 32), (278, y1 + 32)])
    s.arrow([(230, y1 + 112), (278, y1 + 112)])
    s.arrow([(580, y1 + 72), (628, y1 + 72)])
    s.arrow([(900, y1 + 72), (948, y1 + 72)])

    s.decision(1080, y1 + 230, 220, 90, ["Key in both", "extracts?"])
    s.arrow([(1080, y1 + 134), (1080, y1 + 183)])
    card(s, 650, y1 + 200, 260, 60, ["missing_in_new, extra_in_new", "the key is in one extract only"], kind="error")
    red_arrow(s, [(970, y1 + 230), (912, y1 + 230)], label="no", label_at=(941, y1 + 224))
    s.decision(1080, y1 + 360, 220, 90, ["Equal after", "normalizing?"])
    s.arrow([(1080, y1 + 275), (1080, y1 + 313)], label="yes", label_at=(1090, y1 + 300), label_anchor="start")
    card(s, 650, y1 + 330, 260, 60, ["Match", "not reported"], kind="ok")
    s.arrow([(970, y1 + 360), (912, y1 + 360)], label="yes", label_at=(941, y1 + 354))
    s.decision(1080, y1 + 490, 220, 90, ["Numbers, at most", "0.01 apart?"])
    s.arrow([(1080, y1 + 405), (1080, y1 + 443)], label="no", label_at=(1090, y1 + 430), label_anchor="start")
    card(s, 650, y1 + 460, 260, 60, ["Rounding (tolerance)", "listed apart, not a failure"], kind="ok")
    s.arrow([(970, y1 + 490), (912, y1 + 490)], label="yes", label_at=(941, y1 + 484))
    card(s, 970, y1 + 590, 220, 60, ["value_changed", "same key, another value"], kind="error")
    red_arrow(s, [(1080, y1 + 535), (1080, y1 + 588)], label="no", label_at=(1090, y1 + 566), label_anchor="start")

    card(s, 30, y1 + 200, 560, 104, ["Result per table", "OK: equal row counts and checksums, no sum off by more than",
                                     "0.01, and no difference (rounding is allowed);",
                                     "else DIFFERENT, and the exit code is 1"], kind="ok", step=4)
    s.arrow([(765, y1 + 134), (765, y1 + 167), (310, y1 + 167), (310, y1 + 198)], label="counts, checksums, sums",
            label_at=(540, y1 + 161))
    card(s, 30, y1 + 340, 560, 124, ["In this project (python migration/parity.py)",
                                     "dim_customer: OK, rows 5 / 5, checksum equal",
                                     "fact_sales: DIFFERENT, rows 12 / 12, checksum differs",
                                     "value_changed key 4500000107|000020 net_value 1250.0000 -> 1205.00",
                                     "sum mismatch group 0000100023 net_value 3144.2900 -> 3099.29"], kind="ok")
    s.arrow([(310, y1 + 304), (310, y1 + 338)])
    s.arrow([(970, y1 + 620), (450, y1 + 620), (450, y1 + 466)], dashed=True, label="every difference is printed",
            label_at=(710, y1 + 614))
    s.h = y1 + 672
    finish(s, "09_tsql_and_parity.svg", [
        "A: Found = findings in current/sqlpool (41 in all); target/warehouse, rewritten by hand, gives none. The rules "
        "reflect the Fabric Warehouse limits at the time of writing.",
        "B: numbers in dark circles = the execution order of one comparison. The only difference in the fake data is "
        "the planted one; the sum check points to the same customer."])


if __name__ == "__main__":
    current_vs_target()
    migration_steps()
    tenant_scoped_ingestion()
    data_model()
    folder_map()
    tests()
    architecture()
    conversion_rules()
    tsql_and_parity()
    print("wrote 9 SVG files to", OUT)
