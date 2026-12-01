# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {}
# META }

# MARKDOWN ********************

# # Fact build (stand-in)
# 
# The orchestration pipeline calls this notebook only after every dimension layer succeeded, so a fact is never built on half-loaded dimensions.
# 
# The real fact logic is shown in project 01 (`nb_build_sales_facts`). This stand-in only returns a status, so the pipeline sample is complete.

# CELL ********************

def fact_build_result(layers_loaded):
    """Status the pipeline reads after the fact step.

    Example: fact_build_result(3) -> {"status": "Succeeded", "layers_loaded": 3}
    """
    return {"status": "Succeeded", "layers_loaded": layers_loaded}

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
