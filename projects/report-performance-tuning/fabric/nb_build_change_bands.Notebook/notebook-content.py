# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": { "name": "synapse_pyspark" },
# META   "dependencies": {
# META     "lakehouse": { "default_lakehouse_name": "lh_gold" }
# META   }
# META }

# MARKDOWN ********************

# # nb_build_change_bands
# Builds the Gold table `gold.dim_change_band`: the value bands that the report's two change slicers offer.
# 
# - **Why a table:** the stock value change and the moving price change depend on the two dates the user picks, so they are measures, not columns. Power BI cannot join a measure to a range, so the model reads this table as a slicer with no relationship, and one measure per group says whether a row's change falls in a picked band (Kimball's dynamic value banding).
# - **Why in Gold and not in DAX:** a limit is a row here. Changing a limit is a new run of this notebook and a model refresh, not a measure edit. The limits are checked before they are written: no gap, no overlap, every value in exactly one band.
# - **Band rules:** lower limit included, upper limit excluded, an empty limit is open. A change of exactly 0 has its own band (`zero`), and so does "no value on one of the days" (`blank`): in DAX a blank equals 0, so neither may hide inside a range band.

# PARAMETERS CELL ********************

gold_table = "lh_gold.gold.dim_change_band"

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## The band definitions
# One row per band. `band_kind` is `range`, `zero` or `blank`. The stock value change is never blank (a missing day counts as 0), so its group has no blank band.
# The price change is a fraction of the first day's price (0.05 = 5 %), so plants with different currencies compare.

# CELL ********************

VALUE_GROUP = "Stock value change"
PRICE_GROUP = "Moving price change"

BAND_DEFINITIONS = [
    # band_group,  band_sort, band_name,                         lower,  upper,  band_kind
    (VALUE_GROUP, 1, "Increase 2,500 EUR or more",               2500.0, None,   "range"),
    (VALUE_GROUP, 2, "Increase 250 to 2,500 EUR",                250.0,  2500.0, "range"),
    (VALUE_GROUP, 3, "Small change (under 250 EUR)",             -250.0, 250.0,  "range"),
    (VALUE_GROUP, 4, "Decrease 250 to 2,500 EUR",                -2500.0, -250.0, "range"),
    (VALUE_GROUP, 5, "Decrease 2,500 EUR or more",               None,   -2500.0, "range"),
    (VALUE_GROUP, 6, "No change",                                None,   None,   "zero"),
    (PRICE_GROUP, 1, "Up 20 % or more",                          0.20,   None,   "range"),
    (PRICE_GROUP, 2, "Up 5 to 20 %",                             0.05,   0.20,   "range"),
    (PRICE_GROUP, 3, "Within 5 % up or down",                    -0.05,  0.05,   "range"),
    (PRICE_GROUP, 4, "Down 5 to 20 %",                           -0.20,  -0.05,  "range"),
    (PRICE_GROUP, 5, "Down 20 % or more",                        None,   -0.20,  "range"),
    (PRICE_GROUP, 6, "No change",                                None,   None,   "zero"),
    (PRICE_GROUP, 7, "No price on one of the days",              None,   None,   "blank"),
]

COLUMNS = ["band_group", "band_sort", "band_name", "lower_value", "upper_value", "band_kind"]
BAND_KINDS = ("range", "zero", "blank")

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Helpers: rows, groups and the band of a value

# CELL ********************

def definitions_as_rows(definitions):
    """The definition tuples as dicts with the Gold column names.

    Example: definitions_as_rows([("G", 1, "No change", None, None, "zero")])
             -> [{"band_group": "G", "band_sort": 1, "band_name": "No change", "lower_value": None, ...}]
    """
    return [dict(zip(COLUMNS, definition)) for definition in definitions]


def rows_of_group(rows, band_group):
    """The rows of one band group, in slicer order."""
    return sorted([row for row in rows if row["band_group"] == band_group], key=lambda row: row["band_sort"])


def band_groups(rows):
    """The band groups, in the order they first appear."""
    groups = []
    for row in rows:
        if row["band_group"] not in groups:
            groups.append(row["band_group"])
    return groups


def value_in_band(row, value):
    """True when a change falls in one band. None means blank (no value on one of the days).

    Example: value_in_band({"band_kind": "range", "lower_value": 250.0, "upper_value": 2500.0}, 250.0) -> True
             value_in_band({"band_kind": "range", "lower_value": 250.0, "upper_value": 2500.0}, 2500.0) -> False
             value_in_band({"band_kind": "zero", "lower_value": None, "upper_value": None}, 0.0) -> True
    """
    if row["band_kind"] == "blank":
        return value is None
    if value is None:
        return False
    if row["band_kind"] == "zero":
        return value == 0
    # range: never 0, lower limit included, upper limit excluded, an empty limit is open
    if value == 0:
        return False
    above_lower = row["lower_value"] is None or value >= row["lower_value"]
    below_upper = row["upper_value"] is None or value < row["upper_value"]
    return above_lower and below_upper


def bands_of_value(group_rows, value):
    """The names of every band of one group that holds the value. A good group always gives exactly one."""
    return [row["band_name"] for row in group_rows if value_in_band(row, value)]

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Checks: no gap, no overlap, one band each for 0 and blank
# The range bands of a group, ordered by their lower limit, must chain: the first is open below, the last is open above, and each upper limit is the next band's lower limit.
# A smaller upper limit leaves a gap; a bigger one makes an overlap.

# CELL ********************

def kind_problems(group_name, group_rows):
    """Problems with band kinds, names and sort numbers inside one group."""
    problems = []
    for row in group_rows:
        if row["band_kind"] not in BAND_KINDS:
            problems.append("%s: band %r has an unknown kind %r" % (group_name, row["band_name"], row["band_kind"]))
        if row["band_kind"] != "range" and (row["lower_value"] is not None or row["upper_value"] is not None):
            problems.append("%s: band %r is %s and must have no limits" % (group_name, row["band_name"], row["band_kind"]))
    if len([row for row in group_rows if row["band_kind"] == "zero"]) != 1:
        problems.append("%s: needs exactly one zero band" % group_name)
    if len([row for row in group_rows if row["band_kind"] == "blank"]) > 1:
        problems.append("%s: has more than one blank band" % group_name)
    sorts = [row["band_sort"] for row in group_rows]
    if len(sorts) != len(set(sorts)):
        problems.append("%s: band_sort is not unique" % group_name)
    names = [row["band_name"] for row in group_rows]
    if len(names) != len(set(names)):
        problems.append("%s: band_name is not unique" % group_name)
    return problems


def lower_sort_key(row):
    """Order range bands by lower limit; the open lower limit comes first."""
    return (row["lower_value"] is not None, row["lower_value"] or 0.0)


def range_problems(group_name, group_rows):
    """Gaps, overlaps and open ends of the range bands of one group."""
    ranges = sorted([row for row in group_rows if row["band_kind"] == "range"], key=lower_sort_key)
    if not ranges:
        return ["%s: has no range band" % group_name]
    problems = []
    if ranges[0]["lower_value"] is not None:
        problems.append("%s: values under %s are in no band" % (group_name, ranges[0]["lower_value"]))
    if ranges[-1]["upper_value"] is not None:
        problems.append("%s: values from %s up are in no band" % (group_name, ranges[-1]["upper_value"]))
    for row in ranges:
        if row["lower_value"] is not None and row["upper_value"] is not None and row["lower_value"] >= row["upper_value"]:
            problems.append("%s: band %r has lower limit >= upper limit" % (group_name, row["band_name"]))
    for current, following in zip(ranges, ranges[1:]):
        upper, next_lower = current["upper_value"], following["lower_value"]
        if upper is None or next_lower is None or upper > next_lower:
            problems.append("%s: bands %r and %r overlap" % (group_name, current["band_name"], following["band_name"]))
        elif upper < next_lower:
            problems.append("%s: gap between %s and %s" % (group_name, upper, next_lower))
    return problems


def band_problems(rows):
    """Every problem of every group; an empty list means the bands can be written."""
    problems = []
    for group_name in band_groups(rows):
        group_rows = rows_of_group(rows, group_name)
        problems += kind_problems(group_name, group_rows)
        problems += range_problems(group_name, group_rows)
    return problems


def build_band_table(definitions):
    """The rows of gold.dim_change_band, checked. Raises ValueError with every problem when a band is wrong."""
    rows = definitions_as_rows(definitions)
    problems = band_problems(rows)
    if problems:
        raise ValueError("The change bands cannot be written:\n- " + "\n- ".join(problems))
    ordered = []
    for group_name in band_groups(rows):
        ordered += rows_of_group(rows, group_name)
    return ordered

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }

# MARKDOWN ********************

# ## Write the Gold table
# The whole table is rewritten on each run: it holds a dozen rows. The model reads it at its next refresh.

# CELL ********************

# fabric-only
from pyspark.sql.types import DoubleType, IntegerType, StringType, StructField, StructType

BAND_SCHEMA = StructType([
    StructField("band_group", StringType(), False),
    StructField("band_sort", IntegerType(), False),
    StructField("band_name", StringType(), False),
    StructField("lower_value", DoubleType(), True),
    StructField("upper_value", DoubleType(), True),
    StructField("band_kind", StringType(), False),
])

band_rows = build_band_table(BAND_DEFINITIONS)
band_frame = spark.createDataFrame([tuple(row[column] for column in COLUMNS) for row in band_rows], BAND_SCHEMA)
band_frame.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(gold_table)
print("Wrote %d bands to %s" % (len(band_rows), gold_table))

# METADATA ********************

# META { "language": "python", "language_group": "synapse_pyspark" }
