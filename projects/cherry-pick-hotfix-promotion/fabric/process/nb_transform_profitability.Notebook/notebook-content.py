# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse": "00000000-0000-0000-0000-0000000022a3",
# META       "default_lakehouse_name": "lh_gold",
# META       "default_lakehouse_workspace_id": "00000000-0000-0000-0000-0000000022a0"
# META     }
# META   }
# META }

# MARKDOWN ********************

# # nb_transform_profitability
# Builds the Gold profitability fact from the Silver profitability lines of both SAP source systems.
# 
# **The hotfix this project promotes** is in `material_cost_columns`: the material cost of `SYS_B` is the sum
# of three SAP value fields (VV301, VV302, VV303). The first version looked the columns up by their full
# Silver name; when the column-mapping control table renamed them, it found none and the cost became 0 without an error.
# The fixed version finds each column by its SAP field code at the end of the name:
# 
# - a missing field is a warning in the log, and counts as 0;
# - two columns with the same field code stop the run;
# - an empty value counts as 0.

# PARAMETERS CELL ********************

source_system = "SYS_B"

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

MATERIAL_COST_FIELDS = ["VV301", "VV302", "VV303"]


def find_column_by_sap_field(columns, field_code):
    """The one column whose name ends in _<field code>, or None.

    Example: find_column_by_sap_field(["net_sales_VV010", "material_direct_VV301"], "VV301") -> "material_direct_VV301"
    """
    matches = [column for column in columns if column.upper().endswith("_" + field_code.upper())]
    if len(matches) > 1:
        raise ValueError("SAP field %s is in more than one column: %s" % (field_code, ", ".join(matches)))
    return matches[0] if matches else None


def material_cost_columns(columns, field_codes):
    """(columns found, field codes missing) for the material cost fields.

    Example: material_cost_columns(["material_direct_VV301"], ["VV301", "VV302"]) -> (["material_direct_VV301"], ["VV302"])
    """
    found, missing = [], []
    for code in field_codes:
        column = find_column_by_sap_field(columns, code)
        if column is None:
            missing.append(code)
        else:
            found.append(column)
    return found, missing


def material_cost_expression(found_columns):
    """Spark column: minus the sum of the found columns, empty values as 0 (costs are negative in Gold).

    Example: material_cost_expression(["material_direct_VV301"]) -> -(coalesce(material_direct_VV301, 0))
    """
    from pyspark.sql import functions as F

    total = F.lit(0.0)
    for column in found_columns:
        total = total + F.coalesce(F.col(column).cast("double"), F.lit(0.0))
    return -total

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

# fabric-only
from pyspark.sql import functions as F

# Step 1: the Silver lines of the source system
lines = spark.read.table("lh_silver.profitability_lines").where(F.col("source_system") == source_system)

# Step 2: find the material cost fields by SAP field code; a missing one is a warning, not a silent 0
found, missing = material_cost_columns(lines.columns, MATERIAL_COST_FIELDS)
for code in missing:
    print("WARNING: SAP field %s not found in the data; it counts as 0" % code)

# Step 3: material cost and material margin
fact = (
    lines.withColumn("material_cost", material_cost_expression(found))
    .withColumn("material_margin", F.col("net_sales") + F.col("material_cost"))
)

# Step 4: replace the rows of this source system in the Gold fact
fact.write.mode("overwrite").option("replaceWhere", "source_system = '%s'" % source_system).saveAsTable("fact_profitability")

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
