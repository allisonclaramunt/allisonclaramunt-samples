"""Run the code cells of a Fabric notebook (git format) locally, so tests can call its functions.

Example:
    nb = load_notebook("projects/metadata-driven-file-ingestion/fabric/nb_load_file.Notebook")
    rows = nb.read_registered_files(config_df)

What it does:
    1. Reads notebook-content.py from the item folder.
    2. Splits it into cells on the "# CELL", "# PARAMETERS CELL" and "# MARKDOWN" markers.
    3. Keeps code cells only; skips markdown, METADATA blocks and cells that start with "# fabric-only".
    4. Drops Fabric magic lines (%pip, %run, %%configure).
    5. Runs the remaining cells in order in one namespace and returns it.
"""

from pathlib import Path
from types import SimpleNamespace

CELL_MARKERS = ("# CELL ********************", "# PARAMETERS CELL ********************")
OTHER_MARKERS = ("# MARKDOWN ********************", "# METADATA ********************")
FABRIC_ONLY_TAG = "# fabric-only"


def _notebook_file(path):
    """Accept either the .Notebook folder or the notebook-content.py file itself."""
    path = Path(path)
    if path.is_dir():
        path = path / "notebook-content.py"
    return path


def _split_code_cells(text):
    """Return the code of each code cell, in order. Markdown and metadata blocks are left out."""
    cells = []
    current = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped in CELL_MARKERS:
            current = []
            cells.append(current)
            continue
        if stripped in OTHER_MARKERS:
            current = None
            continue
        if current is not None:
            current.append(line)
    return ["\n".join(cell).strip("\n") for cell in cells]


def _runnable(cell_code):
    """True when a cell can run outside Fabric."""
    first_line = cell_code.lstrip().splitlines()[0] if cell_code.strip() else ""
    return bool(cell_code.strip()) and not first_line.strip().startswith(FABRIC_ONLY_TAG)


def _drop_magics(cell_code):
    """Remove Fabric magic lines such as %pip install or %run."""
    return "\n".join(line for line in cell_code.splitlines() if not line.lstrip().startswith("%"))


def load_notebook(path, **injected):
    """Run a notebook's local cells and return its names (functions, constants) as attributes.

    injected: objects the cells expect to exist, for example spark=spark_session.
    """
    text = _notebook_file(path).read_text(encoding="utf-8")
    namespace = dict(injected)
    for cell_code in _split_code_cells(text):
        if _runnable(cell_code):
            exec(compile(_drop_magics(cell_code), str(path), "exec"), namespace)
    return SimpleNamespace(**{k: v for k, v in namespace.items() if not k.startswith("__")})
