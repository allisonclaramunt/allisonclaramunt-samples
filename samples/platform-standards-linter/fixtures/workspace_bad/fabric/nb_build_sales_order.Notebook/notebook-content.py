# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse": "00000000-0000-0000-0000-000000000000",
# META       "default_lakehouse_name": "lh_gold",
# META       "default_lakehouse_workspace_id": "00000000-0000-0000-0000-000000000000"
# META     }
# META   }
# META }

# MARKDOWN ********************

# # Gold fact: sales order items
# Grain: one row per sales order item and source system.
# 
# Runs after every Silver load of the run, so both source systems are present.

# CELL ********************

def customer_key_or_unknown(sk_customer):
    """Surrogate key of the customer, or -1 when the lookup found nothing. Example: customer_key_or_unknown(None) -> -1."""
    if sk_customer is None:
        return -1
    return sk_customer

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
