"""The logic of meta.usp_build_column_map in plain Python, before and after the fix, so the tests can compare them.

Rows are dicts shaped like the tables in 00_meta_tables.sql:
    driver row     {"source_system": "SYS_A", "source_table": "AFKO", ...}
    source column  {"source_system", "source_table", "column_name", "column_text", "column_position"}
    map row        {"source_system", "source_table", "source_column", "destination_column", "column_position"}

Both versions return only the NEW map rows, as the procedure's INSERT adds only rows that are missing.
"""


def table_key(row):
    """The (system, table) key of a row. Example: table_key({"source_system": "SYS_A", "source_table": "AFKO"}) -> ("SYS_A", "AFKO")."""
    return (row["source_system"], row["source_table"])


def column_key(system, table, column):
    """The (system, table, column) key of a map row. Example: column_key("SYS_A", "AFKO", "AUFNR")."""
    return (system, table, column)


def registered_tables_before(batch_rows, intraday_rows):
    """Before the fix: tables from the batch driver only (the intraday driver is ignored: the defect).

    Example: registered_tables_before([{"source_system": "SYS_A", "source_table": "AFKO"}], [AFRU row]) -> {("SYS_A", "AFKO")}
    """
    tables = set()
    for row in batch_rows:
        tables.add(table_key(row))
    return tables


def registered_tables_fixed(batch_rows, intraday_rows):
    """After the fix: the union of both driver tables; a table in both counts once.

    Example: registered_tables_fixed([AFKO row], [AFRU row, AFKO row]) -> {("SYS_A", "AFKO"), ("SYS_A", "AFRU")}
    """
    tables = set()
    # Step 1: the batch driver
    for row in batch_rows:
        tables.add(table_key(row))
    # Step 2: the intraday driver
    for row in intraday_rows:
        tables.add(table_key(row))
    return tables


def destination_name(column_name, column_text):
    """Silver name of a source column: its dictionary text in snake case, or the technical name when there is no text.

    Example: destination_name("AUFNR", "Order number") -> "order_number"
             destination_name("ZZFLAG", "") -> "zzflag"
    """
    text = column_text.strip()
    if text != "":
        return text.replace(" ", "_").lower()
    return column_name.lower()


def existing_column_keys(existing_map):
    """The (system, table, column) keys already in the map. Example: {("SYS_A", "AFKO", "AUFNR")}."""
    keys = set()
    for row in existing_map:
        keys.add(column_key(row["source_system"], row["source_table"], row["source_column"]))
    return keys


def new_map_rows(tables, source_columns, existing_map):
    """Map rows for the source columns of the given tables that have no map row yet (additive only).

    Example: new_map_rows({("SYS_A", "AFRU")}, [AFRU.RUECK column], []) -> [{"source_column": "RUECK", ...}]
    """
    already_mapped = existing_column_keys(existing_map)
    rows = []
    for column in source_columns:
        # Step 1: only columns of a registered table
        if table_key(column) not in tables:
            continue
        # Step 2: skip columns that are already mapped (their names are never changed)
        key = column_key(column["source_system"], column["source_table"], column["column_name"])
        if key in already_mapped:
            continue
        # Step 3: a new map row
        rows.append({
            "source_system": column["source_system"],
            "source_table": column["source_table"],
            "source_column": column["column_name"],
            "destination_column": destination_name(column["column_name"], column["column_text"]),
            "column_position": column["column_position"],
        })
    return rows


def build_column_map_before(batch_rows, intraday_rows, source_columns, existing_map):
    """One run of the procedure as it was before the fix; returns the rows it would add."""
    tables = registered_tables_before(batch_rows, intraday_rows)
    return new_map_rows(tables, source_columns, existing_map)


def build_column_map_fixed(batch_rows, intraday_rows, source_columns, existing_map):
    """One run of the fixed procedure; returns the rows it would add."""
    tables = registered_tables_fixed(batch_rows, intraday_rows)
    return new_map_rows(tables, source_columns, existing_map)
