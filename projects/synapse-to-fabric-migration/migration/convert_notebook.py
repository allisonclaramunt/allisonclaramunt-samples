"""Convert Synapse notebooks (.ipynb) into Fabric notebooks in git format (notebook-content.py).

What changes:
- Cells: markdown -> "# MARKDOWN" blocks ("# " before every line), the cell tagged "parameters" ->
  "# PARAMETERS CELL", other code -> "# CELL", each code cell followed by its METADATA block.
- mssparkutils -> notebookutils: the import line goes (notebookutils is built into Fabric) and every
  "mssparkutils." becomes "notebookutils.".
- abfss:// paths on the data lake -> OneLake paths, from the "paths" of migration/mapping.json.
  A data-lake path that is not in the mapping goes to the manual review list.
- Magics: %%sql, %%spark, %%sparkr become Spark SQL / Scala / R cells ("# MAGIC" lines); %%pyspark is
  dropped (Python is the default). %%configure, %run and %pip are kept and listed for review; %%csharp
  and unknown magics are kept as "# MAGIC" comments and listed for review (Fabric has no .NET for Spark).
- Synapse-only APIs (the dedicated-pool connector synapsesql, getSecret with a linked service,
  TokenLibrary) are kept, marked with a "# MANUAL REVIEW:" comment and listed for review.
- Cells that touch Fabric (spark., notebookutils, OneLake paths) start with "# fabric-only", so the local
  test loader skips them, as in the other projects of this repository.
- The Synapse Spark pool settings of the notebook (a365ComputeOptions) are dropped; the default lakehouse
  of the mapping is set instead.

Usage (from the project folder):
    python migration/convert_notebook.py      # current/notebooks -> target/fabric, review list in migration/

Example:
    result = convert_notebook("nb_x", ipynb_dict, mapping)
    result["content"]        # text of notebook-content.py
    result["manual_review"]  # [{"item", "cell", "effort", "finding", "action"}]
    result["notes"]          # what was changed automatically
"""

import csv
import json
import re
import sys
from pathlib import Path

SAMPLE = Path(__file__).resolve().parent.parent
PLATFORM_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json"
REVIEW_COLUMNS = ["item", "cell", "effort", "finding", "action"]

MSSPARKUTILS_IMPORT = "from notebookutils import mssparkutils"
DATA_LAKE_PATH = re.compile(r"abfss://[A-Za-z0-9-]+@[A-Za-z0-9-]+\.dfs\.core\.windows\.net[^\s\"']*")
FABRIC_TOUCH = re.compile(r"\bspark\.|notebookutils|abfss://|synapsesql")

# Cell magic -> (Fabric cell language, written as "# MAGIC" lines?)
CELL_LANGUAGES = {
    "sql": ("sparksql", True),
    "spark": ("scala", True),
    "sparkr": ("r", True),
    "pyspark": ("python", False),
    "configure": ("python", False),
}
API_RULES = [
    (re.compile(r"synapsesql|com\.microsoft\.spark\.sqlanalytics"),
     "Synapse dedicated-pool connector (synapsesql)",
     "Remove the write: wh_sales reads lh_silver.dbo.<table> by a cross-database query (target/warehouse)"),
    (re.compile(r"getSecret\(\s*[^,()]+,\s*[^,()]+,\s*[^,()]+\)"),
     "getSecret with a linked service",
     "Fabric has no linked services: call notebookutils.credentials.getSecret(<vault url>, <secret name>)"),
    (re.compile(r"\bTokenLibrary\b"),
     "TokenLibrary (Synapse only)",
     "Use notebookutils.credentials.getToken(<audience>)"),
]
LINE_MAGIC_REVIEW = {
    "run": "Check that the referenced notebook was migrated with the same name",
    "pip": "Prefer a library in the Fabric environment over a session install",
}


# ---------------------------------------------------------------- reading the .ipynb

def review(review_list, item, cell, finding, action, effort="Medium"):
    """Add one manual-review line. effort: Medium = check or small edit, High = rebuild by hand."""
    review_list.append({"item": item, "cell": cell, "effort": effort, "finding": finding, "action": action})


def cell_text(cell):
    """The source of a cell as one string (ipynb stores a list of lines)."""
    source = cell.get("source", "")
    return "".join(source) if isinstance(source, list) else source


def notebook_cells(ipynb):
    """[(kind, text)] with kind 'markdown', 'parameters' or 'code'. Empty cells are left out."""
    cells = []
    for cell in ipynb.get("cells", []):
        text = cell_text(cell).strip("\n")
        if not text.strip():
            continue
        if cell.get("cell_type") == "markdown":
            cells.append(("markdown", text))
        elif "parameters" in cell.get("metadata", {}).get("tags", []):
            cells.append(("parameters", text))
        else:
            cells.append(("code", text))
    return cells


def cell_magic(text):
    """Name of the cell magic on the first line, or None. Example: '%%sql\\nSELECT 1' -> 'sql'."""
    first = text.lstrip().splitlines()[0].strip()
    if first.startswith("%%"):
        return first[2:].split()[0].lower() if len(first) > 2 else None
    return None


def line_magics(text):
    """Names of the line magics in a cell. Example: '%run nb_x\\n%pip install y' -> ['run', 'pip']."""
    names = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("%") and not stripped.startswith("%%"):
            names.append(stripped[1:].split()[0].lower() if len(stripped) > 1 else "")
    return names


# ---------------------------------------------------------------- rewriting code

def rename_mssparkutils(text):
    """Drop the mssparkutils import and call notebookutils instead. Returns (text, changed)."""
    kept = [line for line in text.splitlines() if line.strip() != MSSPARKUTILS_IMPORT]
    new_text = "\n".join(kept).replace("mssparkutils.", "notebookutils.")
    return new_text, new_text != text


def map_paths(text, paths):
    """Replace mapped data-lake roots with OneLake roots. Returns (text, mapped_count, unmapped_paths).

    Example: 'abfss://raw@stcontosolake.dfs.core.windows.net/erp' with the raw root mapped
    -> 'abfss://<workspace>@onelake.dfs.fabric.microsoft.com/<lh_bronze>/Files/raw/erp'.
    """
    mapped = 0
    for source_root in sorted(paths, key=len, reverse=True):
        count = text.count(source_root)
        if count:
            text = text.replace(source_root, paths[source_root])
            mapped += count
    unmapped = DATA_LAKE_PATH.findall(text)
    return text, mapped, unmapped


def api_findings(text):
    """[(finding, action)] for the Synapse-only APIs a cell uses."""
    return [(finding, action) for pattern, finding, action in API_RULES if pattern.search(text)]


def touches_fabric(text):
    """True when a Python cell reads or writes data or calls notebookutils (so tests must skip it)."""
    return bool(FABRIC_TOUCH.search(text))


def as_magic_lines(text):
    """Write a non-Python cell as Fabric stores it: '# MAGIC ' before every line."""
    return "\n".join(("# MAGIC " + line).rstrip() for line in text.splitlines())


# ---------------------------------------------------------------- writing notebook-content.py

def meta_block(data):
    """A METADATA block: the JSON with '# META ' before every line."""
    body = "\n".join("# META " + line for line in json.dumps(data, indent=2).splitlines())
    return "# METADATA ********************\n\n" + body


def header(lakehouse):
    """File header with the kernel and the default lakehouse."""
    meta = {
        "kernel_info": {"name": "synapse_pyspark"},
        "dependencies": {
            "lakehouse": {
                "default_lakehouse": lakehouse["id"],
                "default_lakehouse_name": lakehouse["name"],
                "default_lakehouse_workspace_id": lakehouse["workspace_id"],
            }
        },
    }
    return "# Fabric notebook source\n\n" + meta_block(meta)


def markdown_block(text):
    """A MARKDOWN block. An empty line becomes '# ' with the space."""
    lines = ["# " + line if line.strip() else "# " for line in text.splitlines()]
    return "# MARKDOWN ********************\n\n" + "\n".join(lines)


def code_block(text, language, marker="CELL"):
    """A code cell (or the PARAMETERS CELL) followed by its METADATA block."""
    cell = "# %s ********************\n\n%s" % (marker, text)
    return cell + "\n\n" + meta_block({"language": language, "language_group": "synapse_pyspark"})


# ---------------------------------------------------------------- one cell

def convert_code_cell(index, text, mapping, item, review_list, notes):
    """One code cell -> (Fabric code, language). Adds review lines and notes as it goes."""
    magic = cell_magic(text)
    if magic in ("sql", "spark", "sparkr"):
        language = CELL_LANGUAGES[magic][0]
        notes.append("cell %d: %%%%%s kept as a %s cell" % (index, magic, language))
        mapped_text, mapped, unmapped = map_paths(text, mapping["paths"])
        flag_unmapped(index, unmapped, item, review_list)
        return as_magic_lines(mapped_text), language
    if magic == "pyspark":
        notes.append("cell %d: %%%%pyspark dropped (Python is the default)" % index)
        text = "\n".join(text.splitlines()[1:])
        magic = None
    if magic == "configure":
        review(review_list, item, index, "%%configure session settings",
               "Check the sizes against the Fabric capacity, or move them to the environment")
        return text, "python"
    if magic is not None:
        review(review_list, item, index, "%%%%%s has no Fabric equivalent" % magic,
               "Rewrite the cell in PySpark; it is kept as comments for now", effort="High")
        return as_magic_lines(text), "python"
    return convert_python(index, text, mapping, item, review_list, notes), "python"


def convert_python(index, text, mapping, item, review_list, notes):
    """A Python cell: mssparkutils, paths, line magics, Synapse-only APIs, the fabric-only tag."""
    text, renamed = rename_mssparkutils(text)
    if renamed:
        notes.append("cell %d: mssparkutils -> notebookutils" % index)
    text, mapped, unmapped = map_paths(text, mapping["paths"])
    if mapped:
        notes.append("cell %d: %d data-lake path(s) mapped to OneLake" % (index, mapped))
    flag_unmapped(index, unmapped, item, review_list)
    for name in line_magics(text):
        review(review_list, item, index, "%%%s line magic" % name,
               LINE_MAGIC_REVIEW.get(name, "Check that Fabric supports this magic"))
    findings = api_findings(text)
    for finding, action in findings:
        review(review_list, item, index, finding, action, effort="High")
    prefix = []
    if touches_fabric(text):
        prefix.append("# fabric-only")
    for finding, action in findings:
        prefix.append("# MANUAL REVIEW: %s. %s." % (finding, action))
    return "\n".join(prefix + [text])


def flag_unmapped(index, unmapped, item, review_list):
    """One review line per data-lake path that the mapping does not cover."""
    for path in unmapped:
        review(review_list, item, index, "data-lake path not in the mapping: %s" % path,
               "Add its root to the paths of migration/mapping.json")


# ---------------------------------------------------------------- one notebook

def convert_notebook(name, ipynb, mapping):
    """One Synapse notebook -> {"name", "content", "manual_review", "notes"}."""
    review_list, notes = [], []
    if ipynb.get("metadata", {}).get("a365ComputeOptions"):
        notes.append("Synapse Spark pool settings dropped; default lakehouse %s set" % mapping["default_lakehouse"]["name"])
    blocks = [header(mapping["default_lakehouse"])]
    for index, (kind, text) in enumerate(notebook_cells(ipynb), start=1):
        if kind == "markdown":
            blocks.append(markdown_block(text))
        elif kind == "parameters":
            blocks.append(code_block(text, "python", marker="PARAMETERS CELL"))
        else:
            code, language = convert_code_cell(index, text, mapping, name, review_list, notes)
            blocks.append(code_block(code, language))
    if name not in mapping["items"]:
        review(review_list, name, "-", "notebook has no logicalId in the mapping", "Add it to migration/mapping.json")
    return {"name": name, "content": "\n\n".join(blocks) + "\n", "manual_review": review_list, "notes": notes}


# ---------------------------------------------------------------- files

def write_lf(path, text):
    """Write a text file with LF line endings on every OS (git stores the projects with LF)."""
    with open(str(path), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def write_item(result, mapping, out_folder):
    """Write <name>.Notebook/.platform and notebook-content.py; return the item folder."""
    folder = Path(out_folder) / (result["name"] + ".Notebook")
    folder.mkdir(parents=True, exist_ok=True)
    platform = {
        "$schema": PLATFORM_SCHEMA,
        "metadata": {"type": "Notebook", "displayName": result["name"]},
        "config": {"version": "2.0", "logicalId": mapping["items"][result["name"]]["logicalId"]},
    }
    write_lf(folder / ".platform", json.dumps(platform, indent=2) + "\n")
    write_lf(folder / "notebook-content.py", result["content"])
    return folder


def write_review(rows, path):
    """The manual review list as CSV."""
    with open(str(path), "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=REVIEW_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def convert_all(notebooks_folder, mapping, out_folder):
    """Convert every .ipynb of a folder; return the list of results."""
    results = []
    for path in sorted(Path(notebooks_folder).glob("*.ipynb")):
        ipynb = json.loads(path.read_text(encoding="utf-8"))
        result = convert_notebook(path.stem, ipynb, mapping)
        write_item(result, mapping, out_folder)
        results.append(result)
    return results


def main():
    mapping = json.loads((SAMPLE / "migration" / "mapping.json").read_text(encoding="utf-8"))
    results = convert_all(SAMPLE / "current" / "notebooks", mapping, SAMPLE / "target" / "fabric")
    write_review([line for r in results for line in r["manual_review"]], SAMPLE / "migration" / "review_notebooks.csv")
    for result in results:
        print("%-22s %d change(s), %d manual review line(s)" % (result["name"], len(result["notes"]), len(result["manual_review"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
