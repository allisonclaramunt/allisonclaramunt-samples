"""Read a semantic model in TMDL: its tables, their columns, measures and hierarchies.

Standard library only. Only the part of TMDL the front-end test needs is read:
'table', '\\tcolumn', '\\tmeasure', '\\thierarchy', '\\t\\tlevel' and the level's '\\t\\t\\tcolumn:' line.

    model = read_model("fabric/sm_plant_output.SemanticModel")
    model["fact_production"]["measures"]   -> {"Confirmed Quantity", "Scrap Quantity", ...}
    model["dim_date"]["hierarchies"]       -> {"Calendar": {"Year": "year", "Month": "month_name", "Week": "iso_week"}}
"""

import re
from pathlib import Path

TABLE_LINE = re.compile(r"^table\s+(.+?)\s*$")
COLUMN_LINE = re.compile(r"^\tcolumn\s+(.+?)\s*(=.*)?$")
MEASURE_LINE = re.compile(r"^\tmeasure\s+(.+?)\s*=")
HIERARCHY_LINE = re.compile(r"^\thierarchy\s+(.+?)\s*$")
LEVEL_LINE = re.compile(r"^\t\tlevel\s+(.+?)\s*$")
LEVEL_COLUMN_LINE = re.compile(r"^\t\t\tcolumn:\s*(.+?)\s*$")


def unquote_name(name):
    """A TMDL name without its single quotes.

    Example: unquote_name("'Scrap %'") -> "Scrap %"; unquote_name("year") -> "year"
    """
    name = name.strip()
    if len(name) >= 2 and name[0] == "'" and name[-1] == "'":
        return name[1:-1].replace("''", "'")
    return name


def empty_table():
    """The shape of one table in the model dictionary."""
    return {"columns": set(), "measures": set(), "hierarchies": {}}


def read_table_file(text):
    """(table name, table dict) of one tables/<name>.tmdl file.

    Example: "table dim_plant\\n\\tcolumn plant\\n" -> ("dim_plant", {"columns": {"plant"}, ...})
    """
    name, table = None, empty_table()
    hierarchy, level = None, None
    for line in text.splitlines():
        # Step 1: the table itself
        match = TABLE_LINE.match(line)
        if match:
            name = unquote_name(match.group(1))
            continue
        # Step 2: columns and measures, one tab deep
        match = COLUMN_LINE.match(line)
        if match:
            table["columns"].add(unquote_name(match.group(1)))
            hierarchy = None
            continue
        match = MEASURE_LINE.match(line)
        if match:
            table["measures"].add(unquote_name(match.group(1)))
            hierarchy = None
            continue
        # Step 3: a hierarchy, its levels and the column behind each level
        match = HIERARCHY_LINE.match(line)
        if match:
            hierarchy = unquote_name(match.group(1))
            table["hierarchies"][hierarchy] = {}
            continue
        match = LEVEL_LINE.match(line)
        if match and hierarchy:
            level = unquote_name(match.group(1))
            table["hierarchies"][hierarchy][level] = None
            continue
        match = LEVEL_COLUMN_LINE.match(line)
        if match and hierarchy and level:
            table["hierarchies"][hierarchy][level] = unquote_name(match.group(1))
    return name, table


def read_model(model_dir):
    """{table name: {"columns", "measures", "hierarchies"}} of a SemanticModel folder.

    Example: read_model("fabric/sm_plant_output.SemanticModel")["dim_plant"]["columns"] -> {"plant_key", "plant", "plant_name"}
    """
    model = {}
    for path in sorted((Path(model_dir) / "definition" / "tables").glob("*.tmdl")):
        name, table = read_table_file(path.read_text(encoding="utf-8"))
        if name:
            model[name] = table
    return model
