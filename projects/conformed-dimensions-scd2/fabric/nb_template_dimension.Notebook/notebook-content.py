# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {}
# META }

# MARKDOWN ********************

# # nb_template_dimension
# The template every Gold dimension is built from. **Copy it, never run it.** A copy fills in the parameters
# and the blocks marked `FILL IN`, switches the optional blocks on or off, and deletes the guidance cells.
# 
# | Block | What it does | In a copy |
# |---|---|---|
# | Parameters | Grain table, code and name columns, Silver and Gold tables | Fill in |
# | Guard | Stops while a `<placeholder>` is left | Keep |
# | 1. Keys from the control table | Member code from the key flag in `meta.column_map` | Keep |
# | 2. Versions per system | SCD Type 2 versions of each SAP system | Keep |
# | 3. Combine systems | SYS_A wins, SYS_B fills; or **optional block A**: system prefix | Keep one path |
# | 4. Text | **Optional block B**: the member's text, E > D > local | Keep or delete |
# | 5. Links | Keys of other dimensions, with -1 / -2 | Fill in or delete |
# | 6. Finish | Code name, member and version keys, -1 / -2 rows | Keep |
# | 7. DQ | Structural checks stop the load; others warn | Keep, add warnings |

# CELL ********************

%run nb_lib_dimensions

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# PARAMETERS CELL ********************

dimension_name = "<dimension, for example customer>"
grain_table = "<SAP grain table, for example KNA1>"
code_column = "<Dimension>Code"
name_column = "<SAP name field, for example NAME1>"
declared_code = None  # only when the key keeps several fields, for example "LGORT" within "WERKS"
shares_codes_across_systems = True  # False: a code means different things per system (optional block A)
silver_sys_a = "lh_silver.sys_a_<table>"
silver_sys_b = "lh_silver.sys_b_<table>"
gold_table = "lh_gold.dim_<dimension>"
# Optional block B: the text table ("" = no text)
text_table = ""
text_field = ""
keep_text_history = False  # True only when the business asks for texts as they were at the time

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

# ## GUIDANCE - delete in the copy: choosing the grain and the code
# - **The grain table comes first.** A master table (KNA1, T005, T001W) defines the members. A text table only
# describes them: it can miss members or carry extras.
# - **The code comes from the control table.** `business_key_for` reads `is_key = 'X'` and drops MANDT and SPRAS.
# KNA1 gives `KUNNR`, T005 gives `LAND1`. Storage locations (T001L) keep `WERKS` and `LGORT`: set `declared_code = "LGORT"`.
# - **Same code, same meaning in both systems** (countries, currencies, units, a shared customer master):
# `shares_codes_across_systems = True`, one row per code, SYS_A wins and SYS_B fills.
# - **Same code, different meaning** (plants, company codes): `False`, codes become `A-1000` and `B-1000`.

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
    """One timeline per member from both systems.

    Example: a shared code -> SYS_A wins, SYS_B fills; optional block A -> "A-1000" and "B-1000".
    """
    # Standard path: harmonise field by field, then compute once
    if shares_codes_across_systems:
        harmonised = harmonise_systems(versions_a, versions_b, [sap_code], attributes)
        return materialise(harmonised)
    # OPTIONAL BLOCK A: keep the systems apart with a prefix
    return stack_systems_with_prefix(versions_a, versions_b, sap_code)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## GUIDANCE - delete in the copy: texts
# - Delete block 4 when the grain table has no text table of its own (KNA1 has none).
# - Filled example: T005 with text table T005T and text field LANDX. DE has D "Deutschland" in SYS_A and
# E "Germany" in SYS_B: the dimension shows "Germany".
# - By default the text is today's text. `keep_text_history = True` cuts versions where the text changes; a
# text loaded once adds no cut.

# MARKDOWN ********************

# ## 4. OPTIONAL BLOCK B - text

# CELL ********************

def add_text(dimension_versions, column_map_df, sap_code, text_df):
    """Add the member's text: filled first, E > D > local, SYS_A before SYS_B.

    Example: T005 versions + T005T -> each country version gets LANDX.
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

# ## GUIDANCE - delete in the copy: links to other dimensions
# - Another entity appears only as **its key plus its code**. Its names and attributes stay in its own dimension.
# - Filled example (customer to country): `link_dimension(df, "LAND1", country_dim, "CountryCode", "CountryKey", is_mandatory=False)`.
# - **-2 needs evidence from the source. Any doubt means -1.** A mandatory link never gets -2.
# - List every link key in `LINK_KEY_COLUMNS`, so the -1 / -2 rows link to -1 / -2.

# MARKDOWN ********************

# ## 5. FILL IN - links to other dimensions

# CELL ********************

LINK_KEY_COLUMNS = []  # FILL IN, for example ["CountryKey"]


def add_links(df, linked_dimensions):
    """Add the key of each linked dimension.

    Example: {"country": country_dim} -> CountryKey from LAND1.
    """
    linked = df
    # FILL IN: one link_dimension call per link
    return linked

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 6. Finish: code, keys, reserved rows

# CELL ********************

def finish_dimension(df, sap_code):
    """Name the code, add the member and version keys and the -1 / -2 rows.

    Example: KUNNR -> CustomerCode, then member_key, version_key and two reserved rows.
    """
    # The SAP code becomes <Dimension>Code
    renamed = df.withColumnRenamed(sap_code, code_column)
    # Member key and version key
    keyed = add_member_key(renamed, code_column, shares_codes_across_systems)
    versioned = add_version_key(keyed)
    # Reserved members -1 and -2
    with_reserved = add_reserved_members(versioned, code_column, name_column, LINK_KEY_COLUMNS)
    # Keys first, history last
    return order_dimension_columns(with_reserved, code_column)


def build_dimension(column_map_df, grain_sys_a, grain_sys_b, text_df=None, linked_dimensions=None):
    """Build the whole dimension from Silver: the steps 1 to 6 above.

    Example: build_dimension(column_map_df, kna1_sys_a, kna1_sys_b)
    """
    # 1. Keys from the control table
    sap_code = business_key_for(column_map_df, grain_table, declared_code)
    attributes = attribute_columns_for(column_map_df, grain_table)
    # 2. Versions per system
    versions_a = prepare_system_versions(grain_sys_a, sap_code, attributes)
    versions_b = prepare_system_versions(grain_sys_b, sap_code, attributes)
    # 3. Both systems on one timeline
    combined = combine_systems(versions_a, versions_b, sap_code, attributes)
    # 4. OPTIONAL BLOCK B: text
    if text_table != "":
        combined = add_text(combined, column_map_df, sap_code, text_df)
    # 5. Links to other dimensions
    linked = add_links(combined, linked_dimensions or {})
    # 6. Keys and reserved rows
    return finish_dimension(linked, sap_code)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 7. Data-quality checks

# CELL ********************

def run_checks(dimension_df):
    """Run the structural checks (stop) and this dimension's warnings.

    Example: two current versions for one member -> the load stops.
    """
    results = run_dimension_checks(dimension_df)
    # FILL IN: warnings, for example results.append(check_link_found(dimension_df, "CountryKey"))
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
grain_sys_a = read_silver_table(silver_sys_a)
grain_sys_b = read_silver_table(silver_sys_b)
dimension_df = build_dimension(column_map_df, grain_sys_a, grain_sys_b)
run_checks(dimension_df)
write_gold_table(dimension_df, gold_table)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## DQ rules of this dimension
# **Stop the load:**
# - every member has exactly one current version;
# - each version starts the day after the previous one ends (no gaps, no overlaps);
# - no two rows share a version key.
# 
# **Warn:** FILL IN, for example "customers whose country is not found (CountryKey = -1)".
# 
# The three stop rules are also registered in `meta.dq_check` and run again after the load.
