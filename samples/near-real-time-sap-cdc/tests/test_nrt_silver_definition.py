"""Silver: the materialized lake view is built from the column map and renames columns only."""

from pathlib import Path

import pytest


SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "04_silver_mlv.sql"


def sql_without_comments(path):
    """The statement of a .sql file, without its comment lines."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return "\n".join(line for line in lines if not line.startswith("--")).strip()


def test_generated_definition_matches_the_sql_file(silver_nb, afru_column_map):
    generated = silver_nb.build_mlv_definition("lh_silver.sap.afru", "lh_silver.mirror.AFRU", afru_column_map)
    assert generated == sql_without_comments(SQL_FILE)


def test_every_source_column_lands_renamed(silver_nb, afru_column_map):
    rows = afru_column_map
    lines = silver_nb.rename_lines(rows)
    assert len(lines) == len(rows)
    assert lines[0] == "    RUECK AS confirmation_number,"
    assert lines[-1] == "    STZHL AS reversed_counter"


def test_column_order_follows_the_map_not_the_input(silver_nb):
    rows = [
        {"column_order": "2", "source_column": "RMZHL", "silver_column": "confirmation_counter"},
        {"column_order": "10", "source_column": "ERSDA", "silver_column": "entry_date"},
        {"column_order": "1", "source_column": "RUECK", "silver_column": "confirmation_number"},
    ]
    assert silver_nb.rename_lines(rows) == [
        "    RUECK AS confirmation_number,",
        "    RMZHL AS confirmation_counter,",
        "    ERSDA AS entry_date",
    ]


def test_empty_column_map_is_refused(silver_nb):
    with pytest.raises(ValueError):
        silver_nb.build_mlv_definition("lh_silver.sap.crhd", "lh_silver.mirror.CRHD", [])
