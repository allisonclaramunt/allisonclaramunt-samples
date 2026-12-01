"""Draw the three diagrams of the synapse-to-fabric-migration sample as SVG files (with tools/diagrams/svgkit.py).

    python samples/synapse-to-fabric-migration/diagrams/source/diagrams.py
    python tools/diagrams/render_png.py samples/synapse-to-fabric-migration/diagrams/*.svg
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "tools" / "diagrams"))

from svgkit import Svg  # noqa: E402

RED = "#c62828"
W = 1240


def note(s, y, lines):
    """A plain note line under the picture (left aligned)."""
    s.text(30, y, lines, size=12.5, anchor="start", color="#37474f")


# ---------------------------------------------------------------- 01 current vs target

def current_vs_target():
    s = Svg(W, 660, "01 - What each Synapse item becomes in Fabric")
    left_x, right_x, box_w, box_h = 40, 740, 460, 58
    s.container(20, 55, 500, 565, "Azure Synapse workspace (simulated, current/)")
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


if __name__ == "__main__":
    current_vs_target()
    migration_steps()
    tenant_scoped_ingestion()
    print("wrote 3 SVG files to", OUT)
