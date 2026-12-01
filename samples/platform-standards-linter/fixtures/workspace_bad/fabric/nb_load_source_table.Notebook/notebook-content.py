# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse": "00000000-0000-0000-0000-000000000000",
# META       "default_lakehouse_name": "lh_bronze",
# META       "default_lakehouse_workspace_id": "00000000-0000-0000-0000-000000000000"
# META     }
# META   }
# META }

# MARKDOWN ********************

# # Load one source table into Bronze
# The whole table lands: every row and every column, with no filter.

# PARAMETERS CELL ********************

source_system = "SYS_A"
source_table = "KNA1"

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

def bronze_table_name(source_system, source_table):
    """Bronze table name of a source table. Example: bronze_table_name("SYS_A", "KNA1") -> "sys_a_kna1"."""
    return (source_system + "_" + source_table).lower()

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

# fabric-only
landed_df = spark.read.table("landing." + bronze_table_name(source_system, source_table))
landed_df.write.mode("overwrite").saveAsTable(bronze_table_name(source_system, source_table))

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
