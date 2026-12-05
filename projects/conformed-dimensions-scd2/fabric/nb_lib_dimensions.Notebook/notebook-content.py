# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {}
# META }

# MARKDOWN ********************

# # nb_lib_dimensions
# The shared function library behind every Gold dimension. A dimension notebook loads it with `%run nb_lib_dimensions`.
# 
# Each function does one job, so no dimension notebook builds its own reader, key, history step or join:
# 
# 1. **Business keys from the control table** - the key flag in `meta.column_map`, minus the client and language fields.
# 2. **Keys** - a member key hashed from the code and its system, a version key hashed from the member key and the version start.
# 3. **SCD Type 2 versions** - `valid_from` / `valid_to` / `is_current`, back to back, no gaps, no overlaps.
# 4. **Time slices** - when the master table and its text table both carry history.
# 5. **Two SAP systems** - SYS_A wins, SYS_B fills empty fields, version by version.
# 6. **Text language** - English, then German, then the local language.
# 7. **Reserved members and links** - -1 "Not available" and -2 "Not assigned".
# 8. **DQ checks** - one current version per member, no gaps or overlaps, a unique version key.

# CELL ********************

import datetime
import re

from pyspark.sql import Window
from pyspark.sql import functions as F
from pyspark.sql.types import StructField, StructType

# History bounds: a first version may start at LOW_DATE, an open version ends at HIGH_DATE
LOW_DATE = datetime.date(1900, 1, 1)
HIGH_DATE = datetime.date(9999, 12, 31)

# The two SAP systems: SYS_A wins, SYS_B fills gaps
SYSTEM_A = "SYS_A"
SYSTEM_B = "SYS_B"
SYSTEM_PREFIXES = {SYSTEM_A: "A-", SYSTEM_B: "B-"}

# System part of the member key when a code means the same in both systems
SHARED_KEY_SYSTEM = "SHARED"

# Key fields that never identify a member: the SAP client and the text language
CLIENT_AND_LANGUAGE_FIELDS = ("MANDT", "SPRAS")

# Text languages in order of preference; any other language counts as the local one
PREFERRED_LANGUAGES = ("E", "D")

# Reserved members
NOT_AVAILABLE_KEY = -1
NOT_AVAILABLE_NAME = "Not available"
NOT_ASSIGNED_KEY = -2
NOT_ASSIGNED_NAME = "Not assigned"

# History columns every versioned table carries
HISTORY_COLUMNS = ["valid_from", "valid_to", "is_current"]

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 1. Business keys from the control table
# `meta.column_map` flags the primary-key fields of each SAP table with `is_key = 'X'`. The client (MANDT) and the
# language (SPRAS) are dropped. One field left: that is the member's code. Several left: the notebook must declare it.

# CELL ********************

def read_key_columns(column_map_df, table_name):
    """Return the fields the control table flags as key for one table, in column order.

    Example: KNA1 with MANDT and KUNNR flagged 'X' -> ["MANDT", "KUNNR"]
    """
    # Keep the rows of this table that carry the key flag
    is_this_table = F.col("table_name") == table_name
    is_key = F.col("is_key") == "X"
    key_rows = column_map_df.filter(is_this_table & is_key)
    # Return the field names in their declared order
    ordered = key_rows.orderBy("column_order").select("column_name").collect()
    return [row["column_name"] for row in ordered]


def drop_client_and_language(key_columns):
    """Remove the client and language fields from a key.

    Example: ["MANDT", "SPRAS", "LAND1"] -> ["LAND1"]
    """
    return [column for column in key_columns if column not in CLIENT_AND_LANGUAGE_FIELDS]


def resolve_code_column(key_columns, declared_code=None):
    """Pick the one field that is the member's code.

    Example: ["KUNNR"] -> "KUNNR"; ["WERKS", "LGORT"] stops unless declared_code="LGORT".
    """
    # A declared code wins, but it must be one of the key fields
    if declared_code is not None:
        if declared_code not in key_columns:
            raise ValueError("Declared code {} is not a key field of {}".format(declared_code, key_columns))
        return declared_code
    # One field left: that is the code
    if len(key_columns) == 1:
        return key_columns[0]
    # None or several fields left: the developer must declare the code
    raise ValueError("Key {} does not give one code; set declared_code".format(key_columns))


def business_key_for(column_map_df, table_name, declared_code=None):
    """Return the SAP field that holds the member's code, read from the control table.

    Example: business_key_for(column_map_df, "T005T") -> "LAND1"
    """
    # Read the flagged key fields
    key_columns = read_key_columns(column_map_df, table_name)
    # Drop the client and the language
    own_key = drop_client_and_language(key_columns)
    # One code per member
    return resolve_code_column(own_key, declared_code)


def attribute_columns_for(column_map_df, table_name):
    """Return the non-key fields of one table, in column order.

    Example: T005 -> ["WAERS", "INTCA"]
    """
    # Keep the rows of this table without the key flag
    is_this_table = F.col("table_name") == table_name
    is_not_key = F.col("is_key") != "X"
    attribute_rows = column_map_df.filter(is_this_table & is_not_key)
    # Return the field names in their declared order
    ordered = attribute_rows.orderBy("column_order").select("column_name").collect()
    return [row["column_name"] for row in ordered]

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 2. Member key and version key
# - **Member key:** the same across all versions of a member. A hash of the system part and the code.
# - **Version key:** one per version, never reused. A hash of the member key and the version start.
# 
# Both are positive numbers, so they never clash with the reserved keys -1 and -2.

# CELL ********************

def hash_to_key(*columns):
    """Turn one or more columns into a stable, positive whole-number key.

    Example: hash_to_key("member_key", "valid_from") gives the same number on every run.
    The first 15 hex digits of SHA-256 (60 bits) always fit a positive bigint.
    """
    # Join the values with a separator; NULL becomes an empty text
    parts = [F.coalesce(F.col(column).cast("string"), F.lit("")) for column in columns]
    joined = F.concat_ws("|", *parts)
    # Hash and keep 15 hex digits
    hex_digits = F.substring(F.sha2(joined, 256), 1, 15)
    # Convert the hex digits to a decimal number
    return F.conv(hex_digits, 16, 10).cast("long")


def add_member_key(df, code_column, shares_codes):
    """Add member_key, hashed from the system part and the code.

    Example: customer 0000100023 shared by both systems -> hash("SHARED|0000100023"),
    so a customer that later appears in SYS_B keeps its key.
    """
    # The system part: SHARED when a code means the same in both systems
    if shares_codes:
        key_system = F.lit(SHARED_KEY_SYSTEM)
    else:
        key_system = F.col("source_system")
    with_system = df.withColumn("_key_system", key_system)
    # Hash the system part with the code
    with_key = with_system.withColumn("member_key", hash_to_key("_key_system", code_column))
    return with_key.drop("_key_system")


def add_version_key(df):
    """Add version_key, hashed from the member key and the version start.

    Example: a member whose attributes go back to earlier values still gets a new key,
    because the new version starts on a new date.
    """
    return df.withColumn("version_key", hash_to_key("member_key", "valid_from"))


def add_system_prefix(df, code_column):
    """Prefix the code with its system when a code means different things per system.

    Example: plant 1000 in SYS_A -> "A-1000"; plant 1000 in SYS_B -> "B-1000".
    """
    # Look up the prefix of each row's system
    prefix = (
        F.when(F.col("source_system") == SYSTEM_A, F.lit(SYSTEM_PREFIXES[SYSTEM_A]))
        .when(F.col("source_system") == SYSTEM_B, F.lit(SYSTEM_PREFIXES[SYSTEM_B]))
    )
    # Put it in front of the code
    return df.withColumn(code_column, F.concat(prefix, F.col(code_column)))


def stack_systems_with_prefix(sys_a_versions, sys_b_versions, code_column):
    """Keep both systems' members apart: tag each row with its system, prefix the code, stack.

    Example: 1000 in both systems -> two members, "A-1000" and "B-1000".
    """
    # Tag each side with its system
    tagged_a = sys_a_versions.withColumn("source_system", F.lit(SYSTEM_A))
    tagged_b = sys_b_versions.withColumn("source_system", F.lit(SYSTEM_B))
    # Stack both sides and prefix the code
    stacked = tagged_a.unionByName(tagged_b)
    return add_system_prefix(stacked, code_column)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 3. SCD Type 2 versions
# Input: change rows with a `valid_from` per member. Output: back-to-back versions. A version ends the day before
# the next one starts; the last one stays open until 9999-12-31 and is the current one. A row that repeats the
# attributes of the row before is not a change, so it is merged into it.

# CELL ********************

def attribute_columns_of(df, member_columns):
    """Return every column that is neither a member column nor a history column.

    Example: [LAND1, WAERS, valid_from, valid_to] with member LAND1 -> ["WAERS"]
    """
    excluded = set(member_columns) | set(HISTORY_COLUMNS)
    return [column for column in df.columns if column not in excluded]


def add_attribute_hash(df, attribute_columns):
    """Add one hash over the attributes, so two rows compare in one step.

    Example: ("Vienna", "1010") and ("Vienna", "1010") get the same hash.
    NULL and blank hash differently, so the data shows what the source sent.
    """
    # Mark NULL so it does not look like a blank
    parts = [F.coalesce(F.col(column).cast("string"), F.lit("<NULL>")) for column in attribute_columns]
    # Hash the joined values
    return df.withColumn("_attribute_hash", F.sha2(F.concat_ws("|", *parts), 256))


def close_versions(df, member_columns):
    """Set valid_to and is_current from the start of the next version.

    Example: starts 2021-01-01 and 2023-05-01 -> the first ends 2023-04-30,
    the second ends 9999-12-31 and is current.
    """
    by_member = Window.partitionBy(*member_columns).orderBy("valid_from")
    # The start of the next version, if any
    next_start = F.lead("valid_from").over(by_member)
    # A version ends the day before the next one; the last one stays open
    valid_to = F.coalesce(F.date_sub(next_start, 1), F.lit(HIGH_DATE))
    closed = df.withColumn("valid_to", valid_to)
    # The open version is the current one
    return closed.withColumn("is_current", F.col("valid_to") == F.lit(HIGH_DATE))


def merge_unchanged_versions(df, member_columns):
    """Merge back-to-back versions whose attributes did not change.

    Example: Madrid from 2021-01-01 and Madrid again from 2022-03-01 -> one version from 2021-01-01.
    Needs valid_from and valid_to; returns member columns, attributes and the history columns.
    """
    attribute_columns = attribute_columns_of(df, member_columns)
    hashed = add_attribute_hash(df, attribute_columns)
    by_member = Window.partitionBy(*member_columns).orderBy("valid_from")
    # A row starts a new run when its attributes differ from the row before
    previous_hash = F.lag("_attribute_hash").over(by_member)
    is_change = previous_hash.isNull() | (previous_hash != F.col("_attribute_hash"))
    flagged = hashed.withColumn("_starts_run", F.when(is_change, 1).otherwise(0))
    # Number the runs of each member
    up_to_this_row = by_member.rowsBetween(Window.unboundedPreceding, Window.currentRow)
    numbered = flagged.withColumn("_run", F.sum("_starts_run").over(up_to_this_row))
    # One version per run: the first start and the last end
    first_values = [F.first(column).alias(column) for column in attribute_columns]
    merged = numbered.groupBy(*member_columns, "_run").agg(
        F.min("valid_from").alias("valid_from"),
        F.max("valid_to").alias("valid_to"),
        *first_values
    )
    # The open version is the current one
    current = merged.withColumn("is_current", F.col("valid_to") == F.lit(HIGH_DATE))
    return current.select(*member_columns, *attribute_columns, *HISTORY_COLUMNS)


def build_scd2_versions(change_rows, member_columns):
    """Build SCD Type 2 versions from change rows that carry a valid_from.

    Example: 0000100023 in Vienna (2021-01-01), Graz (2023-05-01), Vienna (2024-09-01)
    -> three versions, back to back, the last one current.
    """
    # 1. Drop rows that were delivered twice
    unique_rows = change_rows.dropDuplicates()
    # 2. Close each version at the start of the next one
    closed = close_versions(unique_rows, member_columns)
    # 3. Merge rows that only repeat the attributes of the row before
    return merge_unchanged_versions(closed, member_columns)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 4. Time slices
# When two timelines describe one member (master and text, or SYS_A and SYS_B), the member's versions are cut
# wherever either timeline changes. Back-to-back slices that end up identical are merged again, so a cut only
# stays where something really changed.
# 
# For a text table, its first version is stretched back to 1900-01-01: a text loaded once, later than the
# master, describes the whole history and adds no cut.

# CELL ********************

def stretch_first_version(versions, member_columns):
    """Let each member's first version start at LOW_DATE.

    Example: a text first loaded on 2022-06-01 then also describes the master's versions before that date.
    """
    by_member = Window.partitionBy(*member_columns).orderBy("valid_from")
    # Find the first version of each member
    is_first = F.row_number().over(by_member) == 1
    # Move its start back to LOW_DATE
    new_start = F.when(is_first, F.lit(LOW_DATE)).otherwise(F.col("valid_from"))
    return versions.withColumn("valid_from", new_start)


def collect_cut_dates(left_versions, right_versions, member_columns):
    """Return every date where either timeline starts a version, once per member.

    Example: master starts 2020-01-01, text starts 2022-07-01 -> both dates.
    """
    left_starts = left_versions.select(*member_columns, "valid_from")
    right_starts = right_versions.select(*member_columns, "valid_from")
    return left_starts.union(right_starts).distinct()


def build_slices(cut_dates, member_columns):
    """Turn cut dates into back-to-back slices.

    Example: 2020-01-01 and 2022-07-01 -> 2020-01-01..2022-06-30 and 2022-07-01..9999-12-31.
    """
    return close_versions(cut_dates, member_columns).drop("is_current")


def attach_version_at(slices, versions, member_columns, prefix):
    """Add the version that is valid at each slice's start, with its columns prefixed.

    Example: the slice from 2022-07-01 gets the version valid 2022-07-01..9999-12-31 as t__LANDX.
    Adds <prefix>present: True when the member had a version at that date.
    """
    # Prefix every column of the versions, so nothing clashes with the slices
    prefixed = versions.select([F.col(column).alias(prefix + column) for column in versions.columns])
    prefixed = prefixed.withColumn(prefix + "present", F.lit(True))
    # Same member, and the slice starts inside the version
    condition = [F.col(column) == F.col(prefix + column) for column in member_columns]
    condition.append(F.col("valid_from") >= F.col(prefix + "valid_from"))
    condition.append(F.col("valid_from") <= F.col(prefix + "valid_to"))
    joined = slices.join(prefixed, condition, "left")
    # No match means the member had no version at that date
    present = F.coalesce(F.col(prefix + "present"), F.lit(False))
    joined = joined.withColumn(prefix + "present", present)
    # Drop the second copy of the member columns
    return joined.drop(*[prefix + column for column in member_columns])


def align_timelines(left_versions, right_versions, member_columns, left_prefix, right_prefix):
    """Line up two timelines of the same members on common slices.

    Example: SYS_A and SYS_B versions of customer 0000100023 -> one row per slice with a__ and b__ columns.
    """
    # 1. Collect the dates where either side changes
    cut_dates = collect_cut_dates(left_versions, right_versions, member_columns)
    # 2. Turn them into back-to-back slices
    slices = build_slices(cut_dates, member_columns)
    # 3. Add the version of each side valid at each slice
    with_left = attach_version_at(slices, left_versions, member_columns, left_prefix)
    return attach_version_at(with_left, right_versions, member_columns, right_prefix)


def unprefixed(columns, prefix):
    """Select prefixed columns back under their own names.

    Example: (["LANDX"], "t__") -> [t__LANDX AS LANDX]
    """
    return [F.col(prefix + column).alias(column) for column in columns]


def slice_master_and_text(master_versions, text_versions, member_columns):
    """Cut the master's versions wherever the master or its text changes.

    Example: master CZ from 2020-01-01; text "Czech Republic" from 2021-01-01, "Czechia" from 2022-07-01
    -> CZ "Czech Republic" 2020-01-01..2022-06-30 and CZ "Czechia" from 2022-07-01.
    """
    # 1. A text's first version describes all earlier history
    stretched = stretch_first_version(text_versions, member_columns)
    # 2. Line up both timelines
    aligned = align_timelines(master_versions, stretched, member_columns, "m__", "t__")
    # 3. Keep the slices where the master member exists
    in_master = aligned.filter(F.col("m__present"))
    # 4. Take the attributes back under their own names
    master_attributes = unprefixed(attribute_columns_of(master_versions, member_columns), "m__")
    text_attributes = unprefixed(attribute_columns_of(text_versions, member_columns), "t__")
    sliced = in_master.select(*member_columns, *master_attributes, *text_attributes, "valid_from", "valid_to")
    # 5. Merge slices where nothing changed
    return merge_unchanged_versions(sliced, member_columns)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 5. Two SAP systems, harmonised field by field
# For a code that means the same in both systems, SYS_A wins and SYS_B fills empty fields (NULL or blank).
# Each slice takes the SYS_B value valid at that time. A code found in one system only keeps that system's row.
# Keys and technical fields are never filled: only the listed fields are.

# CELL ********************

def is_filled(column_name):
    """True when a field holds a real value: not NULL and not blank.

    Example: "EUR" -> True; "" -> False; NULL -> False.
    """
    value = F.col(column_name)
    return value.isNotNull() & (F.trim(value.cast("string")) != "")


def fill_from_sys_b(field):
    """Return the SYS_A value when filled, otherwise the SYS_B value.

    Example: A "RON", B "ROL" -> "RON"; A "", B "EUR" -> "EUR"; A "", no B -> "".
    """
    a_value = F.col("a__" + field)
    b_value = F.col("b__" + field)
    # SYS_A first, then SYS_B, then whatever SYS_A sent (blank stays blank)
    return (
        F.when(is_filled("a__" + field), a_value)
        .when(is_filled("b__" + field), b_value)
        .otherwise(F.coalesce(a_value, b_value))
    )


def winning_system():
    """Name the system a slice's row comes from: SYS_A when it has the member, otherwise SYS_B.

    Example: customer 0000100031 exists in SYS_B only -> "SYS_B".
    """
    return F.when(F.col("a__present"), F.lit(SYSTEM_A)).otherwise(F.lit(SYSTEM_B))


def align_systems(sys_a_versions, sys_b_versions, member_columns):
    """Line up the SYS_A and SYS_B versions of each member on common slices.

    Example: see align_timelines; the prefixes are a__ and b__.
    """
    return align_timelines(sys_a_versions, sys_b_versions, member_columns, "a__", "b__")


def count_fields_from_sys_b(aligned, fill_columns):
    """Count, per field, the slices where SYS_B filled an empty SYS_A value.

    Example: {"WAERS": 1, "INTCA": 0}
    """
    # One sum per field, all in one pass
    sums = []
    for field in fill_columns:
        filled_by_b = F.col("a__present") & ~is_filled("a__" + field) & is_filled("b__" + field)
        sums.append(F.sum(F.when(filled_by_b, 1).otherwise(0)).alias(field))
    row = aligned.agg(*sums).collect()[0]
    # NULL sums (no rows at all) count as zero
    return {field: int(row[field] or 0) for field in fill_columns}


def harmonise_systems(sys_a_versions, sys_b_versions, member_columns, fill_columns):
    """Merge both systems into one timeline per member: SYS_A wins, SYS_B fills empty fields.

    Example: FR in SYS_A with a blank currency and in SYS_B with EUR -> FR with EUR, source_system SYS_A.
    """
    # 1. Line up both timelines
    aligned = align_systems(sys_a_versions, sys_b_versions, member_columns)
    # 2. Report how many fields SYS_B filled
    print("Fields filled from SYS_B:", count_fields_from_sys_b(aligned, fill_columns))
    # 3. Pick each field and the winning system
    picked_fields = [fill_from_sys_b(field).alias(field) for field in fill_columns]
    picked = aligned.select(
        *member_columns,
        winning_system().alias("source_system"),
        *picked_fields,
        "valid_from",
        "valid_to"
    )
    # 4. Merge slices where nothing changed
    return merge_unchanged_versions(picked, member_columns)


def materialise(df):
    """Compute a DataFrame once and keep it, so later steps start from a short plan.

    Example: harmonised = materialise(harmonise_systems(...))
    """
    kept = df.persist()
    kept.count()
    return kept

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 6. Text-language preference
# English first, then German, then the member's own local language. Within a language, SYS_A before SYS_B.
# A filled text beats an empty one, so an English text from SYS_B beats a German one from SYS_A.
# By default a SAP text is today's text: pick from the current text versions.

# CELL ********************

def language_rank(language_column):
    """Rank a text language: English 1, German 2, any other (the local one) 3.

    Example: "E" -> 1, "D" -> 2, "ES" -> 3.
    """
    language = F.col(language_column)
    return (
        F.when(language == PREFERRED_LANGUAGES[0], 1)
        .when(language == PREFERRED_LANGUAGES[1], 2)
        .otherwise(3)
    )


def system_rank():
    """Rank the source system: SYS_A 1, SYS_B 2.

    Example: "SYS_B" -> 2.
    """
    return F.when(F.col("source_system") == SYSTEM_A, 1).otherwise(2)


def pick_preferred_text(texts, member_columns, text_column, language_column="SPRAS"):
    """Keep one text per member: filled first, then E > D > local, then SYS_A > SYS_B.

    Example: DE with D "Deutschland" (SYS_A) and E "Germany" (SYS_B) -> "Germany".
    Two local languages: the lower language code wins, so the pick is stable.
    """
    # Order the candidates of each member by the preference rules
    empty_last = F.when(is_filled(text_column), 0).otherwise(1)
    preference = Window.partitionBy(*member_columns).orderBy(
        empty_last, language_rank(language_column), F.col(language_column), system_rank()
    )
    ranked = texts.withColumn("_preference", F.row_number().over(preference))
    # Keep the best candidate
    return ranked.filter(F.col("_preference") == 1).drop("_preference")


def history_of_preferred_text(text_versions, preferred, member_columns, language_column="SPRAS"):
    """Return the full history of the language and system each member's text was picked from.

    Example: CZ picked in E from SYS_A -> every E version of CZ from SYS_A.
    """
    chosen = preferred.select(*member_columns, language_column, "source_system")
    return text_versions.join(chosen, member_columns + [language_column, "source_system"], "inner")

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 7. Reserved members and links to other dimensions
# | Key | Name | Means |
# |---|---|---|
# | -1 | Not available | A value should exist but was not found, or we cannot tell |
# | -2 | Not assigned | The source says there is none |
# 
# **-2 needs evidence from the source. Any doubt means -1.** On a link from an existing record:
# an empty code gives -2 on an optional link and -1 on a mandatory one; a code found gives its key; a code not
# found gives -1. (A fact also inherits -1 / -2 from the link it comes through, and gets -1 when the record to
# look in does not exist.)

# CELL ********************

def is_empty_code(column_name):
    """True when a code is NULL or blank.

    Example: "" -> True; "AT" -> False.
    """
    value = F.col(column_name)
    return value.isNull() | (F.trim(value) == "")


def nullable_schema(schema):
    """Return the same schema with every column nullable.

    Example: is_current NOT NULL -> is_current NULL, so reserved rows can leave columns empty.
    """
    return StructType([StructField(field.name, field.dataType, True) for field in schema.fields])


def reserved_member_row(columns, key, name, code_column, name_column, link_key_columns):
    """Build one reserved row as a tuple in column order.

    Example: key -1 -> member_key -1, version_key -1, code "-1", name "Not available", valid for all time.
    """
    # Start from an empty value for every column
    values = {column: None for column in columns}
    # Keys, code and name
    values["member_key"] = key
    values["version_key"] = key
    values[code_column] = str(key)
    values[name_column] = name
    # A reserved member links to the same reserved member
    for link_key in link_key_columns:
        values[link_key] = key
    # Valid for all time, and current
    values["valid_from"] = LOW_DATE
    values["valid_to"] = HIGH_DATE
    values["is_current"] = True
    return tuple(values[column] for column in columns)


def add_reserved_members(dimension_df, code_column, name_column, link_key_columns=()):
    """Add the -1 "Not available" and -2 "Not assigned" rows to a dimension.

    Example: a customer dimension with 6 customers -> 8 rows.
    """
    # Build both rows with the dimension's columns
    rows = [
        reserved_member_row(dimension_df.columns, NOT_AVAILABLE_KEY, NOT_AVAILABLE_NAME,
                            code_column, name_column, link_key_columns),
        reserved_member_row(dimension_df.columns, NOT_ASSIGNED_KEY, NOT_ASSIGNED_NAME,
                            code_column, name_column, link_key_columns),
    ]
    schema = nullable_schema(dimension_df.schema)
    reserved = dimension_df.sparkSession.createDataFrame(rows, schema=schema)
    # Stack them under the members
    return dimension_df.unionByName(reserved)


def link_dimension(df, code_column, dimension_df, dimension_code_column, key_column,
                   is_mandatory, none_codes=()):
    """Add the member key of another dimension, with -1 / -2 for the gaps.

    Example (optional country link): LAND1 "AT" -> Austria's member key; "" -> -2; "XX" -> -1.
    none_codes: codes the source confirms as "none"; they count as empty.
    """
    # 1. One row per real member code of the other dimension
    real_members = dimension_df.filter(F.col("member_key") > 0)
    members = real_members.select(
        F.col(dimension_code_column).alias("_link_code"),
        F.col("member_key").alias("_link_key"),
    ).distinct()
    # 2. Look the code up
    joined = df.join(members, F.col(code_column) == F.col("_link_code"), "left")
    # 3. Empty or confirmed "none": -2 on an optional link, -1 on a mandatory one
    empty_or_none = is_empty_code(code_column) | F.col(code_column).isin(list(none_codes))
    if is_mandatory:
        key_when_empty = NOT_AVAILABLE_KEY
    else:
        key_when_empty = NOT_ASSIGNED_KEY
    # 4. Found: its key. Not found: -1
    decided = (
        F.when(empty_or_none, F.lit(key_when_empty))
        .when(F.col("_link_key").isNotNull(), F.col("_link_key"))
        .otherwise(F.lit(NOT_AVAILABLE_KEY))
    )
    linked = joined.withColumn(key_column, decided.cast("long"))
    return linked.drop("_link_code", "_link_key")


def warn_if_empty_mandatory_codes(df, code_column):
    """Print a warning when a mandatory link code is empty, and return how many rows have it.

    Example: 3 customers without a country on a mandatory link -> prints a warning, returns 3.
    """
    empty_rows = df.filter(is_empty_code(code_column)).count()
    if empty_rows > 0:
        print("WARNING: {} rows have an empty mandatory {}; they get -1".format(empty_rows, code_column))
    return empty_rows

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 8. Finishing a dimension and data-quality checks
# Structural problems stop the load: two current versions for one member, a gap or overlap in the history,
# a repeated version key. Everything else warns. The same three rules are registered in `meta.dq_check`
# and run again after the load.

# CELL ********************

def order_dimension_columns(df, code_column):
    """Put the keys first, then the code, the attributes and the history columns.

    Example: member_key, version_key, CustomerCode, NAME1, ..., valid_from, valid_to, is_current
    """
    front = ["member_key", "version_key", code_column]
    middle = [column for column in df.columns if column not in front and column not in HISTORY_COLUMNS]
    return df.select(*front, *middle, *HISTORY_COLUMNS)


def dq_result(check_name, failing_rows, severity):
    """Package the outcome of one check.

    Example: {"check": "one_current_version", "severity": "stop", "failing": 0, "passed": True}
    """
    failing = failing_rows.count()
    return {"check": check_name, "severity": severity, "failing": failing, "passed": failing == 0}


def check_one_current_version(dimension_df):
    """Every member has exactly one current version.

    Example: a member with two open versions fails.
    """
    # Count the current versions of each member
    current_versions = F.sum(F.when(F.col("is_current"), 1).otherwise(0))
    per_member = dimension_df.groupBy("member_key").agg(current_versions.alias("current_versions"))
    # None or several fail
    failing = per_member.filter(F.col("current_versions") != 1)
    return dq_result("one_current_version", failing, "stop")


def check_no_gaps_or_overlaps(dimension_df):
    """Each version starts the day after the previous one ends, and never ends before it starts.

    Example: versions ending 2023-04-30 and starting 2023-05-01 pass; starting 2023-05-03 is a gap.
    """
    by_member = Window.partitionBy("member_key").orderBy("valid_from", "valid_to")
    with_previous = dimension_df.withColumn("_previous_end", F.lag("valid_to").over(by_member))
    # Not back to back with the previous version: a gap or an overlap
    has_previous = F.col("_previous_end").isNotNull()
    not_back_to_back = has_previous & (F.date_sub(F.col("valid_from"), 1) != F.col("_previous_end"))
    # A version that ends before it starts is broken too
    ends_before_start = F.col("valid_to") < F.col("valid_from")
    failing = with_previous.filter(not_back_to_back | ends_before_start)
    return dq_result("no_gaps_or_overlaps", failing, "stop")


def check_unique_version_key(dimension_df):
    """No two rows share a version key, so every member key and start date appear once.

    Example: the same customer delivered twice with different names on one date fails.
    """
    repeated = dimension_df.groupBy("version_key").count().filter(F.col("count") > 1)
    return dq_result("unique_version_key", repeated, "stop")


def check_link_found(dimension_df, link_key_column):
    """Warn when real members link to -1 "Not available".

    Example: a customer with country "XX" -> one failing row, severity warn.
    """
    real_members = dimension_df.filter(F.col("member_key") > 0)
    failing = real_members.filter(F.col(link_key_column) == NOT_AVAILABLE_KEY)
    return dq_result("link_found_" + link_key_column, failing, "warn")


def run_dimension_checks(dimension_df):
    """Run the three structural checks every dimension has.

    Example: [one_current_version, no_gaps_or_overlaps, unique_version_key] results
    """
    return [
        check_one_current_version(dimension_df),
        check_no_gaps_or_overlaps(dimension_df),
        check_unique_version_key(dimension_df),
    ]


def stop_on_failed_checks(results):
    """Print every check; stop the load when a "stop" check failed.

    Example: one_current_version failed -> ValueError naming it.
    """
    # Print every result
    for result in results:
        print(result)
    # Stop on structural failures only
    failed = [r["check"] for r in results if r["severity"] == "stop" and not r["passed"]]
    if failed:
        raise ValueError("Structural DQ checks failed: {}".format(", ".join(failed)))


PLACEHOLDER_PATTERN = re.compile(r"<[^<>]+>")


def stop_if_placeholders_left(parameters):
    """Stop a template copy that still holds template placeholders.

    Example: {"grain_table": "<SAP grain table>"} -> ValueError naming grain_table.
    """
    left = []
    for name, value in parameters.items():
        if isinstance(value, str) and PLACEHOLDER_PATTERN.search(value):
            left.append(name)
    if left:
        raise ValueError("Template placeholders left in: {}".format(", ".join(left)))

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## 9. Reading and writing in Fabric
# Readers for the metadata database and the lakehouses, and the Gold writer. Fabric only.

# CELL ********************

# fabric-only
META_JDBC_URL = "jdbc:sqlserver://<sqldb_meta-server>:1433;database=sqldb_meta"


def read_meta_table(table_name):
    """Read one table of the metadata database.

    Example: read_meta_table("meta.column_map")
    """
    token = notebookutils.credentials.getToken("https://database.windows.net/")
    return (
        spark.read.format("jdbc")
        .option("url", META_JDBC_URL)
        .option("dbtable", table_name)
        .option("accessToken", token)
        .load()
    )


def read_silver_table(table_name):
    """Read one Silver table. Example: read_silver_table("lh_silver.sys_a_kna1")"""
    return spark.read.table(table_name)


def write_gold_table(df, table_name):
    """Replace one Gold table. Example: write_gold_table(dim, "lh_gold.dim_customer")"""
    df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(table_name)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
