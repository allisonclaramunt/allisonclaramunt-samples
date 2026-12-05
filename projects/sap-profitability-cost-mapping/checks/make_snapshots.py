"""Build the two snapshots of the Gold fact that data/snapshots/ holds, on local Spark.

    python checks/make_snapshots.py        (from the project folder, with PySpark installed)

- before: the OLD name-based transformation, after the column map was regenerated -> SYS_B material costs 0.
- after:  the NEW field-code transformation on the same data and the same column map.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from checks import local_inputs as inputs  # noqa: E402
from legacy.old_name_based import old_transform_profitability  # noqa: E402

COLUMN_MAP = "column_map_after_rename.csv"


def build_snapshots(spark, load_notebook):
    """(before, after) snapshots, built from the fake SAP files."""
    transform_nb = load_notebook(inputs.FABRIC / "nb_transform_profitability.Notebook", spark=spark)
    reconcile_nb = load_notebook(inputs.FABRIC / "nb_reconcile_snapshots.Notebook")
    keys = inputs.read_rule()["key_columns"]
    old = lambda df, rows, system: old_transform_profitability(transform_nb, df, rows, system)
    before_fact, _ = inputs.build_fact(spark, old, COLUMN_MAP)
    after_fact, _ = inputs.build_fact(spark, transform_nb.transform_profitability, COLUMN_MAP)
    return inputs.snapshot_of(reconcile_nb, before_fact, keys), inputs.snapshot_of(reconcile_nb, after_fact, keys)


def main():
    import os
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")
    from pyspark.sql import SparkSession
    spark = SparkSession.builder.master("local[1]").config("spark.ui.enabled", "false").getOrCreate()
    load_notebook = inputs.find_notebook_loader()
    before, after = build_snapshots(spark, load_notebook)
    reconcile_nb = load_notebook(inputs.FABRIC / "nb_reconcile_snapshots.Notebook")
    reconcile_nb.write_snapshot_csv(str(inputs.DATA / "snapshots" / "before"), before)
    reconcile_nb.write_snapshot_csv(str(inputs.DATA / "snapshots" / "after"), after)
    print("written: data/snapshots/before and data/snapshots/after (%d rows each)" % len(after["rows"]))
    spark.stop()


if __name__ == "__main__":
    main()
