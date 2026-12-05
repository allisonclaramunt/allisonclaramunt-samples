# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {}
# META }

# MARKDOWN ********************

# # nb_draft_margin_check
# A margin check that is still being written.
# 
# It lives in the folder `InDevelopment`: it must never leave DEV. The pre-release check fails if a release
# would publish it, whatever the folder pattern of the release says.

# CELL ********************

def draft_status():
    """Marks this item as work in progress.

    Example: draft_status() -> "in development"
    """
    return "in development"

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
