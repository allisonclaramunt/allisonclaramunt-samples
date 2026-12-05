# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {}
# META }

# MARKDOWN ********************

# # Run data-quality checks
# Reads the check rows from `meta.dq_check`, turns each row into a small check function and runs it.
# 
# - **One result per check and run:** pass, fail or error, with the failed row count and a few sample keys.
# - **A check that raises becomes "error"** and the other checks still run.
# - **A check that writes no result counts as a problem:** the summary compares checks registered with results written.
# - **Each check names its workspace and lakehouse,** so no check depends on the notebook's default lakehouse.
# 
# The pipeline runs this notebook twice: `check_group = "quality"` (every type but freshness), then `check_group = "freshness"`.

# PARAMETERS CELL ********************

run_id = "local-run"
check_group = "quality"
meta_jdbc_url = "<sqldb-meta-jdbc-url>"
results_workspace = "ws_gold"
results_lakehouse = "lh_gold"

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Imports and shared shapes

# CELL ********************

import json
from collections import namedtuple
from datetime import datetime

from pyspark.sql import Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

# A table named with its workspace and lakehouse.
TableRef = namedtuple("TableRef", ["workspace", "lakehouse", "table"])

# What one check found: failing rows (or groups), a few of their keys, and an optional measured value.
CheckOutcome = namedtuple("CheckOutcome", ["failed_row_count", "sample_keys", "measured_value"])

SAMPLE_KEY_LIMIT = 5
FRESHNESS_TYPES = ("freshness",)

RESULT_SCHEMA = T.StructType([
    T.StructField("check_id", T.IntegerType()),
    T.StructField("check_name", T.StringType()),
    T.StructField("check_type", T.StringType()),
    T.StructField("target_table", T.StringType()),
    T.StructField("status", T.StringType()),
    T.StructField("failed_row_count", T.LongType()),
    T.StructField("measured_value", T.DoubleType()),
    T.StructField("sample_keys", T.StringType()),
    T.StructField("error_message", T.StringType()),
    T.StructField("run_id", T.StringType()),
    T.StructField("run_at", T.TimestampType()),
    T.StructField("run_date", T.DateType()),
])

DIM_CHECK_SCHEMA = T.StructType([
    T.StructField("check_id", T.IntegerType()),
    T.StructField("check_name", T.StringType()),
    T.StructField("check_type", T.StringType()),
    T.StructField("target_table", T.StringType()),
    T.StructField("severity", T.StringType()),
])

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Reading the check control rows

# CELL ********************

def split_list(value):
    """Turn a comma-separated control-table value into a clean list.

    Example: split_list("BUKRS, KUNNR") -> ["BUKRS", "KUNNR"]; split_list("") -> []
    """
    if value is None:
        return []
    parts = [part.strip() for part in str(value).split(",")]
    return [part for part in parts if part]


def has_value(value):
    """True when a control-table cell is filled.

    Example: has_value("") -> False; has_value("is_current = '1'") -> True
    """
    return value is not None and str(value).strip() != ""


def is_true(value):
    """Read a control-table flag that comes from SQL (1 / True) or from a CSV ("1").

    Example: is_true("1") -> True; is_true(0) -> False
    """
    return str(value).strip().lower() in ("1", "true", "x", "yes")


def target_ref(check):
    """The table a check looks at.

    Example: TableRef("ws_gold", "lh_gold", "fact_billing")
    """
    return TableRef(check["target_workspace"], check["target_lakehouse"], check["target_table"])


def other_ref(check):
    """The second table of a check: the dimension (referential) or the source (reconciliation).

    Example: TableRef("ws_gold", "lh_gold", "dim_customer")
    """
    return TableRef(check["ref_workspace"], check["ref_lakehouse"], check["ref_table"])


def table_label(ref):
    """Short name of a table for results and messages.

    Example: table_label(TableRef("ws_gold", "lh_gold", "fact_billing")) -> "lh_gold.fact_billing"
    """
    return f"{ref.lakehouse}.{ref.table}"


def onelake_table_path(ref):
    """OneLake path of a lakehouse table, with the workspace named explicitly.

    Example: abfss://ws_gold@onelake.dfs.fabric.microsoft.com/lh_gold.Lakehouse/Tables/fact_billing
    """
    return f"abfss://{ref.workspace}@onelake.dfs.fabric.microsoft.com/{ref.lakehouse}.Lakehouse/Tables/{ref.table}"


def checks_from_dataframe(config_df):
    """Turn the meta.dq_check rows into a list of plain dicts, one per check.

    Example: [{"check_id": 1, "check_type": "not_null", ...}, ...]
    """
    checks = []
    for row in config_df.collect():
        checks.append(row.asDict())
    return checks


def select_checks(checks, group):
    """Keep the active checks of one group: "freshness" (freshness only) or "quality" (all other types).

    Example: select_checks(checks, "freshness") -> the two freshness checks
    """
    wants_freshness = group == "freshness"
    selected = []
    for check in checks:
        is_freshness = check["check_type"] in FRESHNESS_TYPES
        if is_true(check["is_active"]) and is_freshness == wants_freshness:
            selected.append(check)
    return selected

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Small DataFrame helpers shared by the checks

# CELL ********************

def require_columns(df, columns, ref):
    """Stop with a clear message when a configured column is not in the table.

    Example: require_columns(df, ["KUNNR"], ref) raises ValueError("Columns ['KUNNR'] not found in lh_gold.fact_billing")
    """
    missing = []
    for column in columns:
        # A column can be both the checked column and a sample key: report it once
        if column not in df.columns and column not in missing:
            missing.append(column)
    if missing:
        raise ValueError(f"Columns {missing} not found in {table_label(ref)}")


def apply_row_filter(df, check):
    """Keep only the rows the check is about, using its optional Spark SQL filter.

    Example: row_filter "is_current = '1'" keeps the current versions of a dimension
    """
    if has_value(check.get("row_filter")):
        return df.filter(check["row_filter"])
    return df


def read_target(read_table, check, needed_columns):
    """Read the check's table, check its columns and apply the row filter.

    Example: read_target(read_table, check, ["KUNNR"]) -> the dim_customer rows
    """
    ref = target_ref(check)
    df = read_table(ref)
    require_columns(df, needed_columns, ref)
    return apply_row_filter(df, check)


def sample_key_columns(check, fallback):
    """The columns shown as sample keys: the check's key_columns, or the fallback.

    Example: key_columns "VBELN,POSNR" -> ["VBELN", "POSNR"]
    """
    keys = split_list(check.get("key_columns"))
    if keys:
        return keys
    return fallback


def blank_condition(column):
    """Spark condition for a missing value: NULL or only spaces (SAP often writes blanks).

    Example: df.filter(blank_condition("KUNNR"))
    """
    value = F.col(column)
    return value.isNull() | (F.trim(value.cast("string")) == "")


def key_text_column(key_columns):
    """One text column "value|value" built from the key columns.

    Example: KUNNR 0000100023, source_system SYS_A -> "0000100023|SYS_A"
    """
    parts = []
    for column in key_columns:
        parts.append(F.coalesce(F.col(column).cast("string"), F.lit("")))
    return F.concat_ws("|", *parts)


def collect_sample_keys(df, key_columns):
    """Up to five distinct keys of the failing rows, sorted so the result is stable.

    Example: ["0000100023|SYS_A"]
    """
    keys = df.select(key_text_column(key_columns).alias("sample_key")).distinct()
    rows = keys.orderBy("sample_key").limit(SAMPLE_KEY_LIMIT).collect()
    return [row["sample_key"] for row in rows]


def failing_rows_outcome(failing_df, key_columns):
    """Count the failing rows and keep a few of their keys.

    Example: CheckOutcome(2, ["0000100023|SYS_A"], None)
    """
    failed_count = failing_df.count()
    samples = []
    if failed_count > 0:
        samples = collect_sample_keys(failing_df, key_columns)
    return CheckOutcome(failed_count, samples, None)


def age_in_hours_column(timestamp_column, run_at):
    """Hours between a timestamp column and the run time, both read in the session time zone.

    Example: 2026-11-23 22:00 at a run on 2026-11-28 06:00 -> 104.0
    """
    run_at_text = run_at.strftime("%Y-%m-%d %H:%M:%S")
    seconds = F.unix_timestamp(F.lit(run_at_text)) - F.unix_timestamp(timestamp_column)
    return seconds / 3600.0

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## One builder per check type
# Each builder takes one control row and returns a check function `run(read_table, run_at)` that returns a `CheckOutcome`.
# 
# | Type | Fails when | failed_row_count | measured_value |
# |---|---|---|---|
# | not_null | the column is NULL or blank | failing rows | - |
# | unique_key | a key appears more than once | rows with a repeated key | - |
# | referential | a fact key has no row in the dimension | orphan rows | - |
# | allowed_values | the value is not in the list | failing rows | - |
# | freshness | the newest source extraction is older than max_age_hours | 1 | age in hours |
# | row_count_min | the table has fewer than min_rows | missing rows | row count |
# | reconciliation | a group's Gold total differs from the source by more than tolerance_pct | failing groups | sum of the gaps |

# CELL ********************

def build_not_null_check(check):
    """Rows where the column is NULL or blank.

    Example: dim_customer rows without a KUNNR
    """
    column = check["column_name"]
    keys = sample_key_columns(check, [column])

    def run(read_table, run_at):
        # Step 1: read the rows the check is about
        df = read_target(read_table, check, [column] + keys)
        # Step 2: keep the rows with a missing value
        failing = df.filter(blank_condition(column))
        # Step 3: count them and keep a few keys
        return failing_rows_outcome(failing, keys)

    return run


def build_unique_key_check(check):
    """Rows whose key appears more than once (NULL keys are grouped together too).

    Example: two current rows for customer 0000100023 in SYS_A
    """
    key_columns = split_list(check["key_columns"])

    def run(read_table, run_at):
        # Step 1: read the rows the check is about
        df = read_target(read_table, check, key_columns)
        # Step 2: count the rows per key
        rows_per_key = F.count(F.lit(1)).over(Window.partitionBy(*key_columns))
        counted = df.withColumn("_rows_per_key", rows_per_key)
        # Step 3: every row whose key repeats fails
        failing = counted.filter(F.col("_rows_per_key") > 1)
        return failing_rows_outcome(failing, key_columns)

    return run


def build_referential_check(check):
    """Fact rows whose key has no row in the dimension (orphans).

    Example: a billing row for customer 0000199999, which dim_customer does not have
    """
    column = check["column_name"]
    ref_column = check["ref_column"]
    keys = sample_key_columns(check, [column])

    def run(read_table, run_at):
        # Step 1: read the fact rows
        facts = read_target(read_table, check, [column] + keys)
        # Step 2: read the dimension's keys
        dimension = read_table(other_ref(check))
        require_columns(dimension, [ref_column], other_ref(check))
        dimension_keys = dimension.select(F.col(ref_column).alias(column)).distinct()
        # Step 3: keep the fact rows with no match (anti join)
        orphans = facts.join(dimension_keys, on=column, how="left_anti")
        return failing_rows_outcome(orphans, keys)

    return run


def build_allowed_values_check(check):
    """Rows whose value is not in the allowed list. A blank is not an allowed value.

    Example: billing type S1 when the list is F2, G2, RE
    """
    column = check["column_name"]
    allowed = split_list(check["allowed_values"])
    keys = sample_key_columns(check, [column])

    def run(read_table, run_at):
        # Step 1: read the rows the check is about
        df = read_target(read_table, check, [column] + keys)
        # Step 2: a NULL compares as "not allowed", not as unknown
        is_allowed = F.coalesce(F.col(column).isin(allowed), F.lit(False))
        failing = df.filter(~is_allowed)
        # Step 3: count them and keep a few keys
        return failing_rows_outcome(failing, keys)

    return run


def build_freshness_check(check):
    """Fails when the newest source extraction is older than max_age_hours.

    It reads the data's own extraction column, never the refresh time.
    Example: dim_material extracted 104 hours ago fails a 26-hour limit, even if Gold was loaded an hour ago
    """
    column = check["column_name"]
    max_age_hours = float(check["max_age_hours"])

    def run(read_table, run_at):
        # Step 1: read the rows the check is about
        df = read_target(read_table, check, [column])
        # Step 2: find the newest extraction and its age at run time
        newest = df.agg(F.max(F.to_timestamp(F.col(column))).alias("newest"))
        measured = newest.select(
            F.date_format("newest", "yyyy-MM-dd HH:mm:ss").alias("newest_text"),
            age_in_hours_column(F.col("newest"), run_at).alias("age_hours"),
        ).collect()[0]
        # Step 3: no timestamp at all is a failure, not a pass
        if measured["age_hours"] is None:
            return CheckOutcome(1, [f"no {column} value"], None)
        # Step 4: compare the age with the limit
        age_hours = round(float(measured["age_hours"]), 2)
        if age_hours > max_age_hours:
            return CheckOutcome(1, [f"newest {column} {measured['newest_text']}"], age_hours)
        return CheckOutcome(0, [], age_hours)

    return run


def build_row_count_min_check(check):
    """Fails when the table has fewer rows than min_rows. failed_row_count is the shortfall.

    Example: an empty fact_returns with min_rows 1 -> CheckOutcome(1, ["rows 0, min 1"], 0.0)
    """
    min_rows = int(float(check["min_rows"]))

    def run(read_table, run_at):
        # Step 1: count the rows the check is about
        row_count = read_target(read_table, check, []).count()
        # Step 2: how many rows are missing to reach the minimum
        shortfall = max(min_rows - row_count, 0)
        samples = []
        if shortfall > 0:
            samples = [f"rows {row_count}, min {min_rows}"]
        return CheckOutcome(shortfall, samples, float(row_count))

    return run


def sum_by_group(df, group_columns, value_column, total_name):
    """Sum a money column per group, as a decimal so cents do not drift.

    Example: fact_billing NETWR per BUKRS -> BUKRS 1000, gold_total 3205.25
    """
    total = F.sum(F.col(value_column).cast("decimal(18,2)")).alias(total_name)
    return df.groupBy(*group_columns).agg(total)


def compare_totals(gold_totals, source_totals, group_columns, tolerance_pct):
    """Join Gold and source totals per group and flag the groups within tolerance.

    A group missing on one side counts as 0 there. Allowed gap = tolerance_pct of the source total.
    Example: 3205.25 vs 3210.00 at 0.5 % -> gap -4.75, allowed 16.05, within tolerance
    """
    # Step 1: put both totals side by side (a full join keeps groups found on one side only)
    if group_columns:
        joined = gold_totals.join(source_totals, on=group_columns, how="full_outer")
    else:
        joined = gold_totals.crossJoin(source_totals)
    # Step 2: compute the gap and the allowed gap
    gold = F.coalesce(F.col("gold_total"), F.lit(0))
    source = F.coalesce(F.col("source_total"), F.lit(0))
    allowed_gap = F.abs(source) * F.lit(tolerance_pct / 100.0)
    compared = joined.withColumn("gap", gold - source)
    # Step 3: flag each group
    return compared.withColumn("within_tolerance", F.abs(F.col("gap")) <= allowed_gap)


def build_reconciliation_check(check):
    """Gold total versus source total per group; a group fails when the gap exceeds tolerance_pct.

    Example: BUKRS 2000 Gold 5700.00 vs source 6950.00 fails at 0.5 %
    """
    column = check["column_name"]
    source_column = check["ref_column"]
    group_columns = split_list(check["key_columns"])
    tolerance_pct = float(check["tolerance_pct"])

    def run(read_table, run_at):
        # Step 1: Gold totals per group
        gold_rows = read_target(read_table, check, group_columns + [column])
        gold_totals = sum_by_group(gold_rows, group_columns, column, "gold_total")
        # Step 2: source totals per group
        source_rows = read_table(other_ref(check))
        require_columns(source_rows, group_columns + [source_column], other_ref(check))
        source_totals = sum_by_group(source_rows, group_columns, source_column, "source_total")
        # Step 3: compare and keep the groups outside the tolerance
        compared = compare_totals(gold_totals, source_totals, group_columns, tolerance_pct)
        failing = compared.filter(~F.col("within_tolerance"))
        found = failing_rows_outcome(failing, group_columns)
        # Step 4: report the sum of the gaps as the measured value
        total_gap = compared.agg(F.sum(F.abs(F.col("gap")))).collect()[0][0]
        return CheckOutcome(found.failed_row_count, found.sample_keys, round(float(total_gap or 0), 2))

    return run


CHECK_BUILDERS = {
    "not_null": build_not_null_check,
    "unique_key": build_unique_key_check,
    "referential": build_referential_check,
    "allowed_values": build_allowed_values_check,
    "freshness": build_freshness_check,
    "row_count_min": build_row_count_min_check,
    "reconciliation": build_reconciliation_check,
}


def build_check(check):
    """Turn one control row into its check function.

    Example: build_check({"check_type": "not_null", "column_name": "KUNNR", ...})(read_table, run_at)
    """
    builder = CHECK_BUILDERS.get(check["check_type"])
    if builder is None:
        raise ValueError(f"Unknown check type: {check['check_type']}")
    return builder(check)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Running the checks and shaping the results

# CELL ********************

def base_result(check, run_id, run_at):
    """The fields every result row has, whatever its status.

    Example: {"check_id": 1, "target_table": "lh_gold.dim_customer", "run_id": "run-1", ...}
    """
    return {
        "check_id": int(check["check_id"]),
        "check_name": check.get("check_name"),
        "check_type": check.get("check_type"),
        "target_table": table_label(target_ref(check)),
        "run_id": run_id,
        "run_at": run_at,
        "run_date": run_at.date(),
    }


def outcome_result(check, outcome, run_id, run_at):
    """Result row for a check that ran: "fail" when it found anything, else "pass".

    Example: outcome CheckOutcome(1, ["0000199999"], None) -> status "fail", failed_row_count 1
    """
    result = base_result(check, run_id, run_at)
    result["status"] = "fail" if outcome.failed_row_count > 0 else "pass"
    result["failed_row_count"] = int(outcome.failed_row_count)
    result["measured_value"] = outcome.measured_value
    result["sample_keys"] = "; ".join(outcome.sample_keys)
    result["error_message"] = None
    return result


def short_error_text(error):
    """First line of an error, with its type, cut to 500 characters.

    Example: "KeyError: 'lh_gold.missing_table'"
    """
    lines = str(error).strip().splitlines()
    first_line = lines[0] if lines else ""
    return f"{type(error).__name__}: {first_line}"[:500]


def error_result(check, error, run_id, run_at):
    """Result row for a check that could not run. It counts as a problem, never as a pass.

    Example: status "error", error_message "ValueError: Unknown check type: spelling"
    """
    result = base_result(check, run_id, run_at)
    result["status"] = "error"
    result["failed_row_count"] = None
    result["measured_value"] = None
    result["sample_keys"] = ""
    result["error_message"] = short_error_text(error)
    return result


def run_one_check(check, read_table, run_id, run_at):
    """Build and run one check; any exception becomes an "error" result.

    Example: run_one_check(check, read_table, "run-1", datetime(2026, 11, 28, 6, 0))["status"] -> "fail"
    """
    try:
        check_function = build_check(check)
        outcome = check_function(read_table, run_at)
        return outcome_result(check, outcome, run_id, run_at)
    except Exception as error:
        return error_result(check, error, run_id, run_at)


def run_checks(checks, read_table, run_id, run_at):
    """Run every check, in control-row order; one result per check. A broken check does not stop the rest.

    Example: run_checks(checks, read_table, "run-1", run_at) -> [{"check_id": 1, "status": "fail", ...}, ...]
    """
    results = []
    for check in checks:
        results.append(run_one_check(check, read_table, run_id, run_at))
    return results


def count_status(results, status):
    """How many results have a given status.

    Example: count_status(results, "error") -> 0
    """
    count = 0
    for result in results:
        if result["status"] == status:
            count += 1
    return count


def unrecorded_check_ids(checks, results):
    """Checks that should have run but have no result. A missing result is a failure.

    Example: three checks registered, results for 1 and 2 only -> [3]
    """
    recorded = set()
    for result in results:
        recorded.add(int(result["check_id"]))
    missing = []
    for check in checks:
        if int(check["check_id"]) not in recorded:
            missing.append(int(check["check_id"]))
    return missing


def summarise_results(checks, results):
    """Counts the pipeline reads; problem_count = failed + errors + checks with no result.

    Example: {"checks": 9, "passed": 3, "failed": 6, "errors": 0, "unrecorded": 0, "problem_count": 6}
    """
    failed = count_status(results, "fail")
    errors = count_status(results, "error")
    unrecorded = len(unrecorded_check_ids(checks, results))
    return {
        "checks": len(checks),
        "passed": count_status(results, "pass"),
        "failed": failed,
        "errors": errors,
        "unrecorded": unrecorded,
        "problem_count": failed + errors + unrecorded,
    }


def result_to_tuple(result):
    """One result dict as a tuple in RESULT_SCHEMA order.

    Example: (1, "Customer number filled", "not_null", "lh_gold.dim_customer", "fail", 1, None, ...)
    """
    values = []
    for field in RESULT_SCHEMA.fields:
        values.append(result.get(field.name))
    return tuple(values)


def results_to_dataframe(spark, results):
    """The results as a DataFrame with a fixed schema, ready to append to lh_gold.dq_result.

    Example: results_to_dataframe(spark, results).count() -> one row per check
    """
    rows = []
    for result in results:
        rows.append(result_to_tuple(result))
    return spark.createDataFrame(rows, RESULT_SCHEMA)


def build_check_dimension(spark, checks):
    """The check dimension for the model: exactly one row per check_id.

    A repeated check_id stops the build, so the grain is fixed in Gold and never hidden in the model.
    Example: 11 control rows -> 11 dimension rows
    """
    rows = []
    seen_ids = set()
    for check in checks:
        check_id = int(check["check_id"])
        # Step 1: stop on a repeated id instead of letting the model refresh fail later
        if check_id in seen_ids:
            raise ValueError(f"check_id {check_id} appears more than once in the check configuration")
        seen_ids.add(check_id)
        # Step 2: keep the descriptive fields
        rows.append((check_id, check["check_name"], check["check_type"],
                     table_label(target_ref(check)), check["severity"]))
    return spark.createDataFrame(rows, DIM_CHECK_SCHEMA)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Run in Fabric
# Read the checks, run them, store the results, then read back what was written so a silent check cannot pass.

# CELL ********************

# fabric-only
# Step 1: read the check rows from the metadata database
meta_token = notebookutils.credentials.getToken("https://database.windows.net/")
config_df = (
    spark.read.format("jdbc")
    .option("url", meta_jdbc_url)
    .option("dbtable", "meta.dq_check")
    .option("accessToken", meta_token)
    .load()
)
all_checks = checks_from_dataframe(config_df)
checks = select_checks(all_checks, check_group)


# Step 2: every table is read through its own workspace and lakehouse
def read_lakehouse_table(ref):
    return spark.read.format("delta").load(onelake_table_path(ref))


run_at = datetime.utcnow().replace(microsecond=0)
results = run_checks(checks, read_lakehouse_table, run_id, run_at)

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

# fabric-only
# Step 3: append the results and refresh the check dimension (one row per check)
results_ref = TableRef(results_workspace, results_lakehouse, "dq_result")
dim_check_ref = TableRef(results_workspace, results_lakehouse, "dim_check")
results_to_dataframe(spark, results).write.format("delta").mode("append").save(onelake_table_path(results_ref))
build_check_dimension(spark, all_checks).write.format("delta").mode("overwrite").save(onelake_table_path(dim_check_ref))

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# CELL ********************

# fabric-only
# Step 4: summarise from what was really written for this run and group, then hand the counts to the pipeline
group_check_ids = [int(check["check_id"]) for check in checks]
written_rows = (
    spark.read.format("delta").load(onelake_table_path(results_ref))
    .filter(F.col("run_id") == run_id)
    .filter(F.col("check_id").isin(group_check_ids))
    .collect()
)
written_results = [row.asDict() for row in written_rows]
summary = summarise_results(checks, written_results)
notebookutils.notebook.exit(json.dumps(summary))

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
