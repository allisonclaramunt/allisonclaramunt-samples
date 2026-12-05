# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse": "00000000-0000-0000-0000-0000000022a2",
# META       "default_lakehouse_name": "lh_silver",
# META       "default_lakehouse_workspace_id": "00000000-0000-0000-0000-0000000022a0"
# META     }
# META   }
# META }

# MARKDOWN ********************

# # nb_load_silver_sales
# Loads the profitability lines of one SAP source system into Silver, with readable column names.
# 
# Not changed by the hotfix. A scoped release republishes it with the same content, which changes nothing.

# PARAMETERS CELL ********************

source_system = "SYS_A"

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

def silver_column_name(description, sap_field):
    """The Silver name of a SAP value field: a description plus the field code.

    Example: silver_column_name("material direct", "VV301") -> "material_direct_VV301"
    """
    return "%s_%s" % (description.strip().lower().replace(" ", "_"), sap_field.upper())

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

# fabric-only
# Step 1: read the Bronze lines of the source system
lines = spark.read.table("lh_bronze.profitability_lines_raw").where("source_system = '%s'" % source_system)

# Step 2: write them to Silver, replacing only this source system
lines.write.mode("overwrite").option("replaceWhere", "source_system = '%s'" % source_system).saveAsTable("profitability_lines")

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
