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


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    overview()
    print("written", OUT / "00_overview.svg")
