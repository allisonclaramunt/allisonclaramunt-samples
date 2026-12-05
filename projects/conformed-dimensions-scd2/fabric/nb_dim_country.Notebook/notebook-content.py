# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {}
# META }

# MARKDOWN ********************

# # nb_dim_country
# The Gold country dimension, built from `nb_template_dimension`.
# 
# - **Grain:** SAP country master T005, one member per country code (LAND1).
# - **Two SAP systems:** a country code means the same in SYS_A and SYS_B, so there is one row per code. SYS_A wins,
# SYS_B fills empty fields: FR has no currency (T005.WAERS) in SYS_A, so it takes EUR from SYS_B.
# - **Text:** the country name (T005T.LANDX), English, then German, then the local language.
# - **Text history:** on. The business asked for the country name as it was at the time, so a renamed country
# gets a new version on the day of the new name.
# - **Links:** none.

# CELL ********************

%run nb_lib_dimensions

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# PARAMETERS CELL ********************

dimension_name = "country"
grain_table = "T005"
code_column = "CountryCode"
name_column = "LANDX"
declared_code = None
shares_codes_across_systems = True
silver_sys_a = "lh_silver.sys_a_t005"
silver_sys_b = "lh_silver.sys_b_t005"
gold_table = "lh_gold.dim_country"
# Optional block B: the text table
text_table = "T005T"
text_field = "LANDX"
silver_texts_sys_a = "lh_silver.sys_a_t005t"
silver_texts_sys_b = "lh_silver.sys_b_t005t"
keep_text_history = True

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

    Example: the T005 rows of SYS_A -> one version per country and real change.
    """
    # Keep the code, the attributes and the version start
    selected = grain_df.select(sap_code, *attributes, "valid_from")
    # Build the versions
    return build_scd2_versions(selected, [sap_code])


def combine_systems(versions_a, versions_b, sap_code, attributes):
    """One timeline per country: SYS_A wins, SYS_B fills empty fields.

    Example: RO has RON in SYS_A and ROL in SYS_B -> RON.
    """
    harmonised = harmonise_systems(versions_a, versions_b, [sap_code], attributes)
    return materialise(harmonised)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 4. Text: the country name

# CELL ********************

def add_text(dimension_versions, column_map_df, sap_code, text_df):
    """Add the country name: filled first, E > D > local, SYS_A before SYS_B.

    Example: DE has D "Deutschland" (SYS_A) and E "Germany" (SYS_B) -> "Germany".
    """
    # The text table must describe the same code as the grain table
    text_code = business_key_for(column_map_df, text_table)
    if text_code != sap_code:
        raise ValueError("Text table {} is keyed by {}, not {}".format(text_table, text_code, sap_code))
    # Versions of every text, per language and system
    text_columns = text_df.select(sap_code, "SPRAS", "source_system", text_field, "valid_from")
    text_versions = build_scd2_versions(text_columns, [sap_code, "SPRAS", "source_system"])
    # Pick the preferred language and system from today's texts
    current_texts = text_versions.filter(F.col("is_current"))
    preferred = pick_preferred_text(current_texts, [sap_code], text_field)
    # Text history only when the business asks for it
    if keep_text_history:
        history = history_of_preferred_text(text_versions, preferred, [sap_code])
        history = history.select(sap_code, text_field, "valid_from", "valid_to")
        return slice_master_and_text(dimension_versions, history, [sap_code])
    # Default: today's text on every version
    todays_text = preferred.select(sap_code, text_field)
    return dimension_versions.join(todays_text, sap_code, "left")

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 5-6. Finish: code, keys, reserved rows

# CELL ********************

LINK_KEY_COLUMNS = []


def finish_dimension(df, sap_code):
    """Name the code, add the member and version keys and the -1 / -2 rows.

    Example: LAND1 -> CountryCode, then member_key, version_key and two reserved rows.
    """
    # The SAP code becomes CountryCode
    renamed = df.withColumnRenamed(sap_code, code_column)
    # Member key and version key
    keyed = add_member_key(renamed, code_column, shares_codes_across_systems)
    versioned = add_version_key(keyed)
    # Reserved members -1 and -2
    with_reserved = add_reserved_members(versioned, code_column, name_column, LINK_KEY_COLUMNS)
    # Keys first, history last
    return order_dimension_columns(with_reserved, code_column)


def build_country_dimension(column_map_df, t005_sys_a, t005_sys_b, t005t):
    """Build the country dimension from Silver.

    Example: build_country_dimension(column_map_df, t005_sys_a, t005_sys_b, t005t)
    """
    # 1. Keys from the control table: LAND1, attributes WAERS and INTCA
    sap_code = business_key_for(column_map_df, grain_table, declared_code)
    attributes = attribute_columns_for(column_map_df, grain_table)
    # 2. Versions per system
    versions_a = prepare_system_versions(t005_sys_a, sap_code, attributes)
    versions_b = prepare_system_versions(t005_sys_b, sap_code, attributes)
    # 3. Both systems on one timeline
    combined = combine_systems(versions_a, versions_b, sap_code, attributes)
    # 4. Country name, with its history
    named = add_text(combined, column_map_df, sap_code, t005t)
    # 5-6. No links; keys and reserved rows
    return finish_dimension(named, sap_code)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 7. Data-quality checks

# CELL ********************

def run_checks(dimension_df):
    """Run the structural checks; the load stops when one fails.

    Example: two current versions for one country -> the load stops.
    """
    results = run_dimension_checks(dimension_df)
    stop_on_failed_checks(results)
    return results

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Run

# CELL ********************

# fabric-only
# Read the control table and Silver, build, check, write Gold
column_map_df = read_meta_table("meta.column_map")
t005_sys_a = read_silver_table(silver_sys_a)
t005_sys_b = read_silver_table(silver_sys_b)
t005t = read_silver_table(silver_texts_sys_a).unionByName(read_silver_table(silver_texts_sys_b))
dimension_df = build_country_dimension(column_map_df, t005_sys_a, t005_sys_b, t005t)
run_checks(dimension_df)
write_gold_table(dimension_df, gold_table)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## DQ rules of this dimension
# **Stop the load:**
# - every country has exactly one current version;
# - each version starts the day after the previous one ends (no gaps, no overlaps);
# - no two rows share a version key.
# 
# **Warn:** none yet.
# 
# The three stop rules are also registered in `meta.dq_check` for `lh_gold.dim_country`.
