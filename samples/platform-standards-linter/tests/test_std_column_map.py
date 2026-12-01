"""The column-mapping procedure before and after the fix: intraday-only tables are mapped, nothing else changes."""

import re

import pytest

# Batch driver (meta.load_table)
BATCH = [
    {"source_system": "SYS_A", "source_table": "AFKO"},
    {"source_system": "SYS_A", "source_table": "AFPO"},
    {"source_system": "SYS_B", "source_table": "AFKO"},
]

# Intraday driver (meta.load_table_intraday): AFRU is registered here only; AFKO is in both drivers
INTRADAY = [
    {"source_system": "SYS_A", "source_table": "AFRU"},
    {"source_system": "SYS_A", "source_table": "AFKO"},
]


def source_column(system, table, column, text, position):
    """One row of meta.source_column."""
    return {"source_system": system, "source_table": table, "column_name": column,
            "column_text": text, "column_position": position}


SOURCE_COLUMNS = [
    source_column("SYS_A", "AFKO", "AUFNR", "Order number", 1),
    source_column("SYS_A", "AFKO", "GAMNG", "Total order quantity", 2),
    source_column("SYS_A", "AFPO", "AUFNR", "Order number", 1),
    source_column("SYS_A", "AFPO", "POSNR", "Order item", 2),
    source_column("SYS_B", "AFKO", "AUFNR", "Order number", 1),
    source_column("SYS_A", "AFRU", "RUECK", "Confirmation number", 1),
    source_column("SYS_A", "AFRU", "RMZHL", " Confirmation counter ", 2),
    source_column("SYS_A", "AFRU", "ZZSHIFT", "", 3),               # custom field with no dictionary text
    source_column("SYS_A", "CRHD", "ARBPL", "Work center", 1),       # not registered in any driver
]

# Already mapped: SYS_A AFKO, one column with a name chosen earlier that must survive
EXISTING_MAP = [
    {"source_system": "SYS_A", "source_table": "AFKO", "source_column": "AUFNR",
     "destination_column": "order_number", "column_position": 1},
    {"source_system": "SYS_A", "source_table": "AFKO", "source_column": "GAMNG",
     "destination_column": "planned_quantity", "column_position": 2},
]


def mapped_tables(rows):
    """The (system, table) pairs in some map rows."""
    return sorted(set((row["source_system"], row["source_table"]) for row in rows))


def column_keys(rows):
    """The (system, table, column) keys of some map rows, sorted."""
    return sorted((row["source_system"], row["source_table"], row["source_column"]) for row in rows)


@pytest.fixture
def before_rows(column_map):
    return column_map.build_column_map_before(BATCH, INTRADAY, SOURCE_COLUMNS, EXISTING_MAP)


@pytest.fixture
def fixed_rows(column_map):
    return column_map.build_column_map_fixed(BATCH, INTRADAY, SOURCE_COLUMNS, EXISTING_MAP)


def test_before_the_fix_an_intraday_only_table_gets_no_columns(before_rows):
    assert ("SYS_A", "AFRU") not in mapped_tables(before_rows)
    assert mapped_tables(before_rows) == [("SYS_A", "AFPO"), ("SYS_B", "AFKO")]


def test_after_the_fix_the_intraday_only_table_is_mapped(fixed_rows):
    afru = [row for row in fixed_rows if row["source_table"] == "AFRU"]

    assert [(row["source_column"], row["destination_column"], row["column_position"]) for row in afru] == [
        ("RUECK", "confirmation_number", 1),
        ("RMZHL", "confirmation_counter", 2),
        ("ZZSHIFT", "zzshift", 3),
    ]


def test_the_fix_only_adds_the_missing_tables(before_rows, fixed_rows):
    # Same rows as before, plus the intraday-only table's rows: nothing else changes
    added = [row for row in fixed_rows if row not in before_rows]

    assert all(row in fixed_rows for row in before_rows)
    assert mapped_tables(added) == [("SYS_A", "AFRU")]


def test_existing_map_rows_are_never_changed(fixed_rows):
    # SYS_A AFKO is fully mapped: no new row, so GAMNG keeps "planned_quantity"
    assert ("SYS_A", "AFKO") not in mapped_tables(fixed_rows)


def test_a_table_in_both_drivers_is_mapped_once(column_map):
    rows = column_map.build_column_map_fixed(BATCH, INTRADAY, SOURCE_COLUMNS, [])
    keys = column_keys(rows)

    assert len(keys) == len(set(keys))
    assert keys.count(("SYS_A", "AFKO", "AUFNR")) == 1


def test_second_run_adds_nothing(column_map, fixed_rows):
    after_first_run = EXISTING_MAP + fixed_rows

    assert column_map.build_column_map_fixed(BATCH, INTRADAY, SOURCE_COLUMNS, after_first_run) == []


def test_unregistered_tables_are_never_mapped(fixed_rows):
    assert ("SYS_A", "CRHD") not in mapped_tables(fixed_rows)


def test_no_registered_tables_maps_nothing(column_map):
    assert column_map.build_column_map_fixed([], [], SOURCE_COLUMNS, []) == []


@pytest.mark.parametrize(
    "column, text, expected",
    [
        ("AUFNR", "Order number", "order_number"),
        ("RMZHL", "  Confirmation counter ", "confirmation_counter"),
        ("ZZSHIFT", "", "zzshift"),
        ("ZZSHIFT", "   ", "zzshift"),
    ],
)
def test_destination_name(column_map, column, text, expected):
    assert column_map.destination_name(column, text) == expected


# ---------------------------------------------------------------------------
# The T-SQL says the same as the Python
# ---------------------------------------------------------------------------

def read_sql(sample_dir, name):
    """The text of a script in sql/, without its comment lines."""
    text = (sample_dir / "sql" / name).read_text(encoding="utf-8")
    code_lines = [line for line in text.splitlines() if not line.strip().startswith("--")]
    return "\n".join(code_lines)


def test_fixed_procedure_reads_both_driver_tables_and_before_reads_one(sample_dir):
    before = read_sql(sample_dir, "sp_build_column_map_before.sql")
    fixed = read_sql(sample_dir, "sp_build_column_map_fixed.sql")

    assert "FROM meta.load_table\n" in before
    assert "meta.load_table_intraday" not in before
    assert "FROM meta.load_table\n" in fixed
    assert "FROM meta.load_table_intraday" in fixed
    assert re.search(r"\bUNION\b(?!\s+ALL)", fixed)


@pytest.mark.parametrize("name", ["sp_build_column_map_before.sql", "sp_build_column_map_fixed.sql"])
def test_procedures_are_additive_only(sample_dir, name):
    code = read_sql(sample_dir, name).upper()

    assert "INSERT INTO META.COLUMN_MAP" in code
    assert "WHERE NOT EXISTS" in code
    for statement in ("UPDATE META.COLUMN_MAP", "DELETE FROM META.COLUMN_MAP", "MERGE", "TRUNCATE"):
        assert statement not in code
