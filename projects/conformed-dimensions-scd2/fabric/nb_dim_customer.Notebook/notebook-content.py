# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {}
# META }

# MARKDOWN ********************

# # nb_dim_customer
# The Gold customer dimension, built from `nb_template_dimension`.
# 
# - **Grain:** SAP customer master KNA1, one member per customer number (KNA1.KUNNR), leading zeros kept.
# - **Two SAP systems:** both systems share one customer master, so a customer number means the same in SYS_A and
# SYS_B. SYS_A wins, SYS_B fills empty fields, version by version: the VAT number (KNA1.STCEG) is empty in
# SYS_A for customer 0000100023 and comes from SYS_B from the day SYS_B has it.
# - **Text:** none. KNA1 has no text table of its own (optional block B deleted).
# - **Links:** the country (KNA1.LAND1) as `CountryKey` plus the code. The country's name stays in the country
# dimension. The link is optional: one-time customers carry no country, so an empty LAND1 is "Not assigned" (-2);
# a LAND1 that the country dimension does not know is "Not available" (-1).

# CELL ********************

%run nb_lib_dimensions

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# PARAMETERS CELL ********************

dimension_name = "customer"
grain_table = "KNA1"
code_column = "CustomerCode"
name_column = "NAME1"
declared_code = None
shares_codes_across_systems = True
silver_sys_a = "lh_silver.sys_a_kna1"
silver_sys_b = "lh_silver.sys_b_kna1"
country_dimension_table = "lh_gold.dim_country"
gold_table = "lh_gold.dim_customer"

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

# Guard: stop a copy that still holds template placeholders
stop_if_placeholders_left({
    "dimension_name": dimension_name,
    "grain_table": grain_table,
    "code_column": code_column,
    "name_column": name_column,
    "silver_sys_a": silver_sys_a,
    "silver_sys_b": silver_sys_b,
    "gold_table": gold_table,
})

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 1-3. Keys from the control table, versions per system, combined systems

# CELL ********************

def prepare_system_versions(grain_df, sap_code, attributes):
    """Turn one system's Silver rows into SCD Type 2 versions per member.

    Example: the KNA1 rows of SYS_A -> one version per customer and real change.
    """
    # Keep the code, the attributes and the version start
    selected = grain_df.select(sap_code, *attributes, "valid_from")
    # Build the versions
    return build_scd2_versions(selected, [sap_code])


def combine_systems(versions_a, versions_b, sap_code, attributes):
    """One timeline per customer: SYS_A wins, SYS_B fills empty fields.

    Example: 0000100027 has no name in SYS_A and "Northwind Supply" in SYS_B -> "Northwind Supply".
    """
    harmonised = harmonise_systems(versions_a, versions_b, [sap_code], attributes)
    return materialise(harmonised)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 5. Links to other dimensions

# CELL ********************

LINK_KEY_COLUMNS = ["CountryKey"]


def add_links(df, linked_dimensions):
    """Add the country's member key from LAND1, with -1 / -2 for the gaps.

    Example: "AT" -> Austria's key; "" -> -2 (one-time customer, no country); "XX" -> -1.
    """
    # Optional link: an empty country is the source saying "none"
    return link_dimension(
        df,
        code_column="LAND1",
        dimension_df=linked_dimensions["country"],
        dimension_code_column="CountryCode",
        key_column="CountryKey",
        is_mandatory=False,
    )

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 6. Finish: code, keys, reserved rows

# CELL ********************

def finish_dimension(df, sap_code):
    """Name the code, add the member and version keys and the -1 / -2 rows.

    Example: KUNNR -> CustomerCode, then member_key, version_key and two reserved rows.
    """
    # The SAP code becomes CustomerCode
    renamed = df.withColumnRenamed(sap_code, code_column)
    # Member key and version key
    keyed = add_member_key(renamed, code_column, shares_codes_across_systems)
    versioned = add_version_key(keyed)
    # Reserved members -1 and -2
    with_reserved = add_reserved_members(versioned, code_column, name_column, LINK_KEY_COLUMNS)
    # Keys first, history last
    return order_dimension_columns(with_reserved, code_column)


def build_customer_dimension(column_map_df, kna1_sys_a, kna1_sys_b, country_dimension):
    """Build the customer dimension from Silver and the country dimension.

    Example: build_customer_dimension(column_map_df, kna1_sys_a, kna1_sys_b, dim_country)
    """
    # 1. Keys from the control table: KUNNR; every other KNA1 field is an attribute
    sap_code = business_key_for(column_map_df, grain_table, declared_code)
    attributes = attribute_columns_for(column_map_df, grain_table)
    # 2. Versions per system
    versions_a = prepare_system_versions(kna1_sys_a, sap_code, attributes)
    versions_b = prepare_system_versions(kna1_sys_b, sap_code, attributes)
    # 3. Both systems on one timeline
    combined = combine_systems(versions_a, versions_b, sap_code, attributes)
    # 5. Link to the country
    linked = add_links(combined, {"country": country_dimension})
    # 6. Keys and reserved rows
    return finish_dimension(linked, sap_code)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 7. Data-quality checks

# CELL ********************

def run_checks(dimension_df):
    """Run the structural checks (stop) and the country-link warning.

    Example: customer 0000100026 with country "XX" -> a warning, the load goes on.
    """
    results = run_dimension_checks(dimension_df)
    # Warn on customers whose country is not found
    results.append(check_link_found(dimension_df, "CountryKey"))
    stop_on_failed_checks(results)
    return results

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Run

# CELL ********************

# fabric-only
# Read the control table, Silver and the country dimension, build, check, write Gold
column_map_df = read_meta_table("meta.column_map")
kna1_sys_a = read_silver_table(silver_sys_a)
kna1_sys_b = read_silver_table(silver_sys_b)
country_dimension = spark.read.table(country_dimension_table)
dimension_df = build_customer_dimension(column_map_df, kna1_sys_a, kna1_sys_b, country_dimension)
run_checks(dimension_df)
write_gold_table(dimension_df, gold_table)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## DQ rules of this dimension
# **Stop the load:**
# - every customer has exactly one current version;
# - each version starts the day after the previous one ends (no gaps, no overlaps);
# - no two rows share a version key.
# 
# **Warn:** customers whose country is not found in the country dimension (`CountryKey = -1`).
# 
# The three stop rules are also registered in `meta.dq_check` for `lh_gold.dim_customer`.
