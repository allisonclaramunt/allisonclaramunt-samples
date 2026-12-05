# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {
# META     "lakehouse": { "default_lakehouse_name": "lh_gold" }
# META   }
# META }

# MARKDOWN ********************

# # nb_transform_profitability
# The shared transformation of the profitability data (SAP CO-PA line items) of **one** of the two SAP source systems.
# The pipeline runs it once for SYS_A and once for SYS_B.
# 
# - **Input:** the Silver table of the system. Silver only renames the SAP columns, from the control table `meta.column_map`, to `<long name>_<SAP field>`, for example `not_set_VV216`.
# - **KPIs from control rows:** `meta.kpi_field` says which SAP value fields make each KPI, per system, and with which sign. Example: material costs of SYS_B = -(VV210 + ... + VV220).
# - **Picked by SAP field code, never by long name.** A column is found by the code at the end of its name (`_VV216`), so a new long name in `meta.column_map` cannot drop it.
# - **Three rules:** an empty value counts as 0; a field with no column logs a warning and the others are still added; two columns for one field stop the run with an error.
# - **Margins** are built from the KPIs: material margin, net contribution, gross margin.
# 
# Output: the rows of this system in the Gold fact `lh_gold.gold.fact_profitability`, replaced for this system only.

# PARAMETERS CELL ********************

source_system = "SYS_B"
silver_table = "lh_silver.profitability.ce1oc02"
gold_table = "lh_gold.gold.fact_profitability"
kpi_fields_json = "[]"

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

import json
import logging

from pyspark.sql import functions as F
from pyspark.sql.types import DecimalType

AMOUNT_TYPE = DecimalType(17, 2)
KPI_NAMES = ["ex_factory_sales", "material_costs", "raw_material_costs", "production_costs", "fixed_production_costs"]
MARGIN_NAMES = ["material_margin", "net_contribution", "gross_margin"]
log = logging.getLogger("nb_transform_profitability")

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Find a column by its SAP field code
# Silver names end with the SAP field: `<long name>_<SAP field>`. The long name can change when the column map is
# regenerated; the SAP field code does not. So the code is the only thing this notebook relies on.

# CELL ********************

def sap_field_of(column_name):
    """The SAP field code at the end of a Silver column name.

    Example: sap_field_of("not_set_VV216") -> "VV216"
             sap_field_of("ex_factory_sales_VV010") -> "VV010"
    """
    return column_name.split("_")[-1]


def find_column_by_sap_field(columns, sap_field):
    """The one column whose name ends with "_<sap_field>".

    Returns None when no column has this SAP field. Raises ValueError when more than one has it,
    because adding both would count the cost twice.
    Example: find_column_by_sap_field(["not_set_VV216", "packaging_VV215"], "VV216") -> "not_set_VV216"
             find_column_by_sap_field(["packaging_VV215"], "VV216") -> None
    """
    matches = [name for name in columns if sap_field_of(name) == sap_field]
    if len(matches) > 1:
        raise ValueError("More than one column for SAP field %s: %s" % (sap_field, matches))
    if not matches:
        return None
    return matches[0]

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## KPIs from the control rows
# One row of `meta.kpi_field` = one SAP value field of one KPI in one SAP source system, with its sign (+1 or -1).

# CELL ********************

def parse_kpi_rows(kpi_fields_json):
    """The control rows passed by the pipeline, as a list of dicts.

    Example: parse_kpi_rows('[{"kpi_name": "material_costs", "source_system": "SYS_B", "sap_field": "VV216", "sign": -1}]')
             -> [{"kpi_name": "material_costs", ..., "sign": -1}]
    """
    return json.loads(kpi_fields_json)


def kpi_fields(kpi_rows, kpi_name, source_system):
    """The (SAP field, sign) pairs of one KPI in one system, in a stable order.

    Example: kpi_fields(rows, "raw_material_costs", "SYS_B") -> [("VV212", -1), ("VV215", -1)]
    """
    pairs = [(row["sap_field"], int(row["sign"])) for row in kpi_rows
             if row["kpi_name"] == kpi_name and row["source_system"] == source_system]
    return sorted(pairs)


def cast_value_fields(df):
    """SAP value fields (VVxxx) as decimal amounts; a blank text becomes NULL.

    Example: a column "not_set_VV216" with "210.00" and "" -> 210.00 and NULL
    """
    result = df
    for name in df.columns:
        if sap_field_of(name).startswith("VV"):
            blank_to_null = F.when(F.trim(F.col(name).cast("string")) == "", None).otherwise(F.col(name))
            result = result.withColumn(name, blank_to_null.cast(AMOUNT_TYPE))
    return result


def kpi_column(df, fields, warnings):
    """The sum of sign x field over the given SAP fields, as one column expression.

    - an empty (NULL) value counts as 0;
    - a field with no column is skipped and a warning is added to `warnings` (and logged);
    - two columns for one field raise ValueError (from find_column_by_sap_field).
    Example: kpi_column(df, [("VV210", -1), ("VV211", -1)], warnings) -> -(raw_material_other_VV210 + not_set_VV211)
    """
    total = F.lit(0).cast(AMOUNT_TYPE)
    for sap_field, sign in fields:
        column_name = find_column_by_sap_field(df.columns, sap_field)
        if column_name is None:
            message = "SAP field %s not found in the data: it is not added." % sap_field
            warnings.append(message)
            log.warning(message)
            continue
        value = F.coalesce(F.col(column_name), F.lit(0).cast(AMOUNT_TYPE))
        total = total + value * F.lit(sign)
    return total.cast(AMOUNT_TYPE)


def add_kpis(df, kpi_rows, source_system, warnings):
    """One column per KPI, each built from its control rows.

    Example: add_kpis(df, rows, "SYS_B", warnings) -> df + ex_factory_sales, material_costs, ...
    """
    result = df
    for kpi_name in KPI_NAMES:
        fields = kpi_fields(kpi_rows, kpi_name, source_system)
        result = result.withColumn(kpi_name, kpi_column(df, fields, warnings))
    return result

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Margins
# Costs are negative, so every margin is a plain sum.
# 
# - material margin = ex-factory sales + material costs
# - net contribution = material margin + production costs
# - gross margin = net contribution + fixed production costs

# CELL ********************

def add_margins(df):
    """The three margins, from the KPI columns.

    Example: sales 1000, material -400, production -150, fixed -50
             -> material_margin 600, net_contribution 450, gross_margin 400
    """
    material_margin = F.col("ex_factory_sales") + F.col("material_costs")
    net_contribution = material_margin + F.col("production_costs")
    gross_margin = net_contribution + F.col("fixed_production_costs")
    return (df.withColumn("material_margin", material_margin.cast(AMOUNT_TYPE))
              .withColumn("net_contribution", net_contribution.cast(AMOUNT_TYPE))
              .withColumn("gross_margin", gross_margin.cast(AMOUNT_TYPE)))

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## The whole transformation
# Same steps for both SAP source systems; only the control rows differ.

# CELL ********************

def add_system_and_year(df, source_system):
    """The source system and the fiscal year (first four digits of the period, PERIO = YYYYPPP).

    Example: period_PERIO "2025007" -> fiscal_year 2025
    """
    period_column = find_column_by_sap_field(df.columns, "PERIO")
    return (df.withColumn("source_system", F.lit(source_system))
              .withColumn("fiscal_year", F.substring(F.col(period_column), 1, 4).cast("int")))


def transform_profitability(silver_df, kpi_rows, source_system):
    """Silver rows of one system -> Gold rows with KPIs and margins, plus the warnings raised.

    Example: transform_profitability(silver_sys_b, kpi_rows, "SYS_B") -> (gold_df, [])
    """
    warnings = []
    # Step 1: typed amounts, system and year
    df = add_system_and_year(cast_value_fields(silver_df), source_system)
    # Step 2: the KPIs, each picked by SAP field code from the control rows
    df = add_kpis(df, kpi_rows, source_system, warnings)
    # Step 3: the margins built on them
    df = add_margins(df)
    # Step 4: system and year first, then Silver columns, then KPIs and margins
    first = ["source_system", "fiscal_year"]
    rest = [name for name in df.columns if name not in first]
    return df.select(first + rest), warnings

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

# fabric-only
# Read the Silver table, transform it and replace this system's rows in the Gold fact.
kpi_rows = parse_kpi_rows(kpi_fields_json)
silver_df = spark.read.table(silver_table)
gold_df, warnings = transform_profitability(silver_df, kpi_rows, source_system)

(gold_df.write.format("delta")
        .mode("overwrite")
        .option("replaceWhere", "source_system = '%s'" % source_system)
        .option("mergeSchema", "true")
        .saveAsTable(gold_table))

notebookutils.notebook.exit(json.dumps({"source_system": source_system, "warnings": warnings}))

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
