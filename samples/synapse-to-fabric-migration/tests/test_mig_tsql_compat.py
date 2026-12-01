"""tsql_compat.py: every planted dedicated-pool feature is flagged with a rewrite; the rewritten scripts are clean."""

import pytest

from mig_paths import CURRENT, TARGET  # also puts migration/ on sys.path

import tsql_compat  # noqa: E402

PLANTED = [
    ("01_external_objects.sql", "external_object", "CREATE EXTERNAL DATA SOURCE"),
    ("01_external_objects.sql", "external_object", "CREATE EXTERNAL FILE FORMAT"),
    ("01_external_objects.sql", "external_object", "CREATE EXTERNAL TABLE"),
    ("02_tables.sql", "distribution", "DISTRIBUTION = ROUND_ROBIN"),
    ("02_tables.sql", "distribution", "DISTRIBUTION = REPLICATE"),
    ("02_tables.sql", "distribution", "DISTRIBUTION = HASH(customer_id)"),
    ("02_tables.sql", "clustered_columnstore", "CLUSTERED COLUMNSTORE INDEX"),
    ("02_tables.sql", "heap_or_clustered_index", "HEAP"),
    ("02_tables.sql", "identity", "IDENTITY("),
    ("02_tables.sql", "unicode_text_type", "NVARCHAR"),
    ("02_tables.sql", "datetime_type", "DATETIME"),
    ("02_tables.sql", "money_type", "MONEY"),
    ("03_mv_customer_sales.sql", "materialized_view", "CREATE MATERIALIZED VIEW"),
    ("04_usp_load_fact_sales.sql", "materialized_view", "ALTER MATERIALIZED VIEW"),
    ("04_usp_load_fact_sales.sql", "distribution", "DISTRIBUTION = HASH(customer_id)"),
    ("04_usp_load_fact_sales.sql", "pdw_dmv", "sys.dm_pdw_exec_requests"),
]


@pytest.fixture(scope="module")
def findings():
    return tsql_compat.check_folder(CURRENT / "sqlpool")


@pytest.mark.parametrize("source, rule, found", PLANTED)
def test_each_planted_feature_is_flagged(findings, source, rule, found):
    hits = [f for f in findings if f["source"] == source and f["rule"] == rule and f["found"] == found]
    assert hits, "%s: %s (%s) not flagged" % (source, rule, found)
    assert hits[0]["suggestion"]


def test_line_numbers_point_at_the_feature(findings):
    lines = (CURRENT / "sqlpool" / "03_mv_customer_sales.sql").read_text(encoding="utf-8").splitlines()
    hit = next(f for f in findings if f["rule"] == "materialized_view" and f["source"] == "03_mv_customer_sales.sql")
    assert "CREATE MATERIALIZED VIEW" in lines[hit["line"] - 1]


def test_rewritten_warehouse_scripts_have_no_finding():
    assert tsql_compat.check_folder(TARGET / "warehouse") == []


def test_comments_and_strings_are_not_code():
    sql = ("-- WITH (DISTRIBUTION = HASH(a), HEAP)\n"
           "/* CREATE MATERIALIZED VIEW x\n   NVARCHAR */\n"
           "SELECT '-- not a comment' AS a, 'MONEY' AS b;\n")
    assert tsql_compat.check_sql(sql) == []


def test_lookalike_names_are_not_flagged():
    sql = "CREATE TABLE t (a DATETIME2(6), b VARCHAR(10), c DECIMAL(19,4)); SELECT SYSUTCDATETIME(), ROW_NUMBER() OVER (PARTITION BY a ORDER BY b);"
    assert tsql_compat.check_sql(sql) == []


def test_status_and_effort():
    by_rule = {f["rule"]: f for f in tsql_compat.check_sql("CREATE TABLE t (k INT IDENTITY(1,1)) WITH (DISTRIBUTION = REPLICATE);")}
    assert by_rule["identity"]["status"] == tsql_compat.DIFFERENT
    assert by_rule["distribution"]["status"] == tsql_compat.NOT_SUPPORTED
    assert tsql_compat.effort_of(list(by_rule.values())) == "Medium"
    assert tsql_compat.effort_of(tsql_compat.check_sql("CREATE MATERIALIZED VIEW v AS SELECT 1 AS a")) == "High"
    assert tsql_compat.effort_of([]) == "Low"


def test_every_rule_has_a_suggestion_and_a_known_effort():
    for rule in tsql_compat.RULES:
        assert rule["suggestion"].strip()
        assert rule["effort"] in ("Medium", "High")
        assert rule["status"] in (tsql_compat.NOT_SUPPORTED, tsql_compat.DIFFERENT)
