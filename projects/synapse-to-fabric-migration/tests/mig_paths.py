"""Folders of the synapse-to-fabric-migration sample, and the import paths of its tools (migration/, graph-ingestion/)."""

import sys
from pathlib import Path

SAMPLE = Path(__file__).resolve().parents[1]
CURRENT = SAMPLE / "current"
TARGET = SAMPLE / "target"
DATA = SAMPLE / "data"
GRAPH_NOTEBOOK = SAMPLE / "graph-ingestion" / "fabric" / "nb_ingest_graph.Notebook"

for folder in (SAMPLE / "migration", SAMPLE / "graph-ingestion"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
