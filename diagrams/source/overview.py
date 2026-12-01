"""Draws diagrams/00_overview.svg: where each sample sits on a Microsoft Fabric data platform."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "diagrams"))
from svgkit import Svg  # noqa: E402

OUT = ROOT / "diagrams"


def overview():
    s = Svg(1240, 600, "Where each sample sits on a Microsoft Fabric data platform")

    # Sources (left)
    s.text(130, 78, ["Sources"], size=12.5, color="#455a64", bold_first=True)
    s.db(30, 92, 200, 62, ["SAP", "two systems, change capture"], kind="existing")
    s.box(30, 182, 200, 56, ["Business files", "Excel: budgets, targets"], kind="existing")
    s.box(30, 266, 200, 56, ["REST APIs", "Microsoft Graph, JSON pages"], kind="existing")
    s.box(30, 350, 200, 56, ["Legacy Synapse workspace", "pipelines, notebooks, SQL pool"], kind="existing")

    # Ingestion samples (middle)
    s.text(405, 78, ["Ingestion and migration"], size=12.5, color="#455a64", bold_first=True)
    s.box(280, 92, 250, 62, ["near-real-time-sap-cdc", "SAP data every 12 minutes,", "change gate at every layer"], kind="new", size=12.5)
    s.box(280, 182, 250, 56, ["metadata-driven-file-ingestion", "a new file is one config row"], kind="new", size=12.5)
    s.box(280, 266, 250, 140, ["synapse-to-fabric-migration", "inventory, converters, parity", "and cutover plan;", "multi-tenant Graph ingestion,", "every row scoped to its tenant"], kind="new", size=12.5)

    # OneLake (centre)
    s.container(580, 82, 395, 340, "OneLake · Lakehouse · Delta tables")
    s.db(600, 116, 105, 70, ["Bronze", "raw"], kind="existing")
    s.db(725, 116, 105, 70, ["Silver", "renamed"], kind="existing")
    s.db(850, 116, 105, 70, ["Gold", "modelled"], kind="existing")
    s.arrow([(705, 151), (725, 151)])
    s.arrow([(830, 151), (850, 151)])
    s.box(600, 236, 355, 62, ["conformed-dimensions-scd2", "template + shared library: keys, SCD Type 2,", "two systems harmonised, -1 / -2 members"], kind="new", size=12.5)
    s.box(600, 336, 355, 62, ["orchestration-dependency-layers", "dimension loads in dependency layers,", "idempotent snapshots"], kind="new", size=12.5)
    s.arrow([(902, 236), (902, 186)], label="builds", label_at=(932, 211))
    s.arrow([(777, 336), (777, 298)], label="orders the loads", label_at=(830, 317))

    # Source → ingestion
    s.arrow([(230, 123), (280, 123)])
    s.arrow([(230, 210), (280, 210)])
    s.arrow([(230, 294), (280, 294)])
    s.arrow([(230, 378), (280, 378)])

    # Ingestion → Bronze
    s.arrow([(530, 112), (590, 112), (590, 132), (600, 132)])
    s.arrow([(530, 210), (585, 210), (585, 160), (600, 160)])
    s.arrow([(530, 336), (568, 336), (568, 176), (600, 176)])

    # Consumers (right)
    s.text(1110, 78, ["Consumers"], size=12.5, color="#455a64", bold_first=True)
    s.box(1010, 116, 200, 56, ["Direct Lake models", "and reports"], kind="ok")
    s.box(1010, 206, 200, 56, ["AI agents and", "GenAI applications"], kind="ok")
    s.arrow([(955, 140), (1010, 140)])
    s.arrow([(955, 170), (985, 170), (985, 234), (1010, 234)])

    # Across the platform (bottom)
    s.container(30, 462, 1180, 110, "Across the platform", title_x=44)
    s.box(60, 496, 340, 60, ["data-quality-monitoring", "checks as config, stored results, freshness"], kind="new", size=12.5)
    s.box(450, 496, 340, 60, ["cicd-azure-devops-fabric", "one artifact, DEV → QA → PROD"], kind="new", size=12.5)
    s.box(840, 496, 340, 60, ["platform-standards-linter", "written rules, a linter, reviews"], kind="new", size=12.5)
    s.arrow([(620, 496), (620, 422)], dashed=True, label="check, release, govern", label_at=(700, 446))

    s.save(OUT / "00_overview.svg", auto_legend=True)


def sample_anatomy():
    """01_sample_anatomy.svg: what every sample folder holds and how the parts relate."""
    s = Svg(1240, 470, "What every sample folder holds")
    s.box(40, 70, 260, 70, ["README.md", "start here: diagrams first,", "then short explanations"], kind="ok")
    s.box(40, 180, 260, 60, ["diagrams/", "architecture, run, data model, tests"], kind="ok")
    s.arrow([(170, 140), (170, 180)], label="shows", label_at=(205, 160))
    s.container(350, 60, 520, 320, "The pattern itself")
    s.box(375, 100, 470, 62, ["fabric/", "notebooks, pipelines, semantic models in Fabric git format"], kind="new")
    s.box(375, 190, 205, 62, ["sql/", "metadata tables, seed rows"], kind="new")
    s.box(640, 190, 205, 62, ["data/", "small fake SAP-shaped files"], kind="existing")
    s.box(375, 285, 470, 62, ["tests/", "pytest runs the fabric/ notebook code on the fake data"], kind="new")
    s.arrow([(477, 252), (477, 285)], label="seeds", label_at=(510, 268))
    s.arrow([(742, 252), (742, 285)], label="feeds", label_at=(775, 268))
    s.arrow([(610, 285), (610, 162)], dashed=True)
    s.box(920, 100, 280, 70, ["Fabric workspace", "git sync or fabric-cicd", "imports fabric/ unchanged"], kind="ok")
    s.box(920, 270, 280, 70, ["Your laptop", "the tests run locally,", "no Fabric needed"], kind="ok")
    s.arrow([(845, 131), (920, 131)])
    s.arrow([(845, 316), (920, 305)])
    s.arrow([(300, 105), (375, 131)])
    s.text(40, 420, ["Read a sample in this order: README → diagrams → fabric/ → sql/ → tests/."], size=13, anchor="start", color="#37474f")
    s.save(OUT / "01_sample_anatomy.svg", auto_legend=True)


def local_testing():
    """02_local_testing.svg: how a test runs a Fabric notebook on a laptop, step by step."""
    s = Svg(1240, 330, "How the tests run a Fabric notebook locally")
    steps = [
        ["1. notebook-content.py", "the Fabric notebook,", "exactly as git stores it"],
        ["2. tools/notebook_loader.py", "splits the cells, skips", "'# fabric-only' cells"],
        ["3. Local PySpark", "runs the remaining cells", "and keeps their functions"],
        ["4. pytest test", "calls the functions on", "fake SAP-shaped data"],
        ["5. Assertions", "results, edge cases,", "failures named"],
    ]
    x = 30
    for i, lines in enumerate(steps):
        kind = "ok" if i == len(steps) - 1 else ("existing" if i == 0 else "new")
        s.box(x, 90, 214, 82, lines, kind=kind, size=12.5)
        if i < len(steps) - 1:
            s.arrow([(x + 214, 131), (x + 240, 131)])
        x += 240
    s.box(30, 215, 454, 56, ["Cells marked '# fabric-only'", "read or write lakehouse tables: they run only in Fabric"], kind="plain", size=12.5)
    s.arrow([(377, 215), (377, 172)], dashed=True, label="skipped locally", label_at=(445, 194))
    s.text(30, 305, ["Numbers = execution order."], size=12.5, anchor="start", color="#37474f")
    s.save(OUT / "02_local_testing.svg", auto_legend=True)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    overview()
    sample_anatomy()
    local_testing()
    print("written 00_overview, 01_sample_anatomy, 02_local_testing")
