# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {}
# META }

# MARKDOWN ********************

# # Gold dimension: customer
# Planted naming violation: the name is not lowercase snake case.

# CELL ********************

def customer_label(customer_code, customer_name):
    """Code and name in one label. Example: customer_label("0000100023", "Contoso") -> "0000100023 Contoso"."""
    return customer_code + " " + customer_name

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
