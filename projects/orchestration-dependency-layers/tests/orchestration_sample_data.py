"""Paths, schemas and small readers shared by the tests of this sample.

Example:
    df = read_sap_csv(spark, "dimension_dependency_valid.csv")
"""

from pathlib import Path

from pyspark.sql.types import DateType, DecimalType, StringType, StructField, StructType

SAMPLE = Path(__file__).resolve().parents[1]
DATA = SAMPLE / "data"
SQL = SAMPLE / "sql"
FABRIC = SAMPLE / "fabric"
PLAN_NOTEBOOK = FABRIC / "nb_plan_layers.Notebook"
SNAPSHOT_NOTEBOOK = FABRIC / "nb_write_snapshot.Notebook"

QUANTITY = DecimalType(13, 3)

STOCK_SOURCE_SCHEMA = StructType([
    StructField("data_date", DateType()),
    StructField("source_system", StringType()),
    StructField("WERKS", StringType()),
    StructField("MATNR", StringType()),
    StructField("LGORT", StringType()),
    StructField("LABST", QUANTITY),
    StructField("SPEME", QUANTITY),
    StructField("MEINS", StringType()),
])

STOCK_DAILY_SCHEMA = StructType([
    StructField("snapshot_date", DateType()),
    StructField("source_system", StringType()),
    StructField("WERKS", StringType()),
    StructField("MATNR", StringType()),
    StructField("LGORT", StringType()),
    StructField("LABST", QUANTITY),
    StructField("SPEME", QUANTITY),
    StructField("MEINS", StringType()),
])

STOCK_CHANGE_SCHEMA = StructType(STOCK_DAILY_SCHEMA.fields + [StructField("is_deleted", StringType())])


def read_sap_csv(spark, file_name, schema=None):
    """Read a CSV from data/ the way SAP extracts arrive: text kept as text, blanks as ''.

    Example: MATNR "000000000000100023" keeps its leading zeros; an empty is_active is "".
    """
    # Step 1: read with a header; without a schema every column stays a string
    reader = spark.read.option("header", True)
    if schema is not None:
        reader = reader.schema(schema)
    df = reader.csv(str(DATA / file_name))
    # Step 2: Spark reads empty cells as NULL; SAP sends blank strings
    string_columns = []
    for field in df.schema.fields:
        if isinstance(field.dataType, StringType):
            string_columns.append(field.name)
    return df.fillna("", subset=string_columns)


def sorted_rows(df, columns):
    """The rows of a DataFrame as sorted tuples, for exact comparisons.

    Example: sorted_rows(df, ["WERKS", "LGORT"]) -> [("PL01", "0001"), ("PL01", "0002")]
    """
    rows = []
    for row in df.select(*columns).collect():
        rows.append(tuple(row))
    return sorted(rows, key=str)
