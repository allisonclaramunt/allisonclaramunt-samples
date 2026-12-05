"""The lineage helper: one row per target, source and run, written through the shared read helper."""

import pytest

from dq_sample_helpers import RUN_AT


def test_read_with_lineage_notes_each_source(lineage_nb, spark):
    tables = {
        "lh_silver.vbrp": spark.createDataFrame([("0090000001", "000010")], "VBELN string, POSNR string"),
        "lh_silver.kna1": spark.createDataFrame([("0000100021",)], "KUNNR string"),
    }
    sources = []
    billing = lineage_nb.read_with_lineage(tables.get, sources, "lh_silver.vbrp", "grain")
    lineage_nb.read_with_lineage(tables.get, sources, "lh_silver.kna1", "master_data")
    assert billing.count() == 1
    assert sources == [("lh_silver.vbrp", "grain"), ("lh_silver.kna1", "master_data")]


def test_a_table_read_twice_is_logged_once(lineage_nb):
    sources = [("lh_silver.vbrp", "grain"), ("lh_silver.tvfkt", "text"), ("lh_silver.vbrp", "grain")]
    rows = lineage_nb.build_lineage_rows("run-1", "lh_gold.fact_billing", sources, RUN_AT)
    assert rows == [
        ("run-1", "lh_gold.fact_billing", "lh_silver.vbrp", "grain", RUN_AT),
        ("run-1", "lh_gold.fact_billing", "lh_silver.tvfkt", "text", RUN_AT),
    ]


def test_an_unknown_role_is_refused_before_reading(lineage_nb):
    sources = []

    def read_table(name):
        raise AssertionError("must not read")

    with pytest.raises(ValueError, match="Unknown source role 'misc'"):
        lineage_nb.read_with_lineage(read_table, sources, "lh_silver.vbrp", "misc")
    assert sources == []


def test_pipeline_sources_parameter_becomes_lineage_rows(lineage_nb, spark):
    sources = lineage_nb.parse_sources_json('[["lh_silver.kna1", "master_data"], ["lh_silver.t005t", "lookup"]]')
    rows = lineage_nb.build_lineage_rows("run-2", "lh_gold.dim_customer", sources, RUN_AT)
    lineage_df = lineage_nb.lineage_dataframe(spark, rows)
    assert lineage_df.schema == lineage_nb.LINEAGE_SCHEMA
    assert sorted(row["source_role"] for row in lineage_df.collect()) == ["lookup", "master_data"]
