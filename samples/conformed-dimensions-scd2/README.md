# Sample: conformed Gold dimensions and the framework behind them

A self-contained sample of a pattern I use in Microsoft Fabric data platforms. All names and data are fictitious.

## Diagrams

![The framework](diagrams/01_framework.svg)

How the two SAP systems in Silver, the template, the shared library and the key config come together in the Gold dimensions, and where the checks run.

![The build steps](diagrams/02_build_steps.svg)

The nine steps one dimension notebook runs, in execution order, with what each step reads and when the load stops.

![SCD2 versions and reserved members](diagrams/03_scd2_and_members.svg)

The four versions of customer 0000100023 next to the -1 and -2 rows, and how a link code becomes a key, "Not available" or "Not assigned".

The Mermaid version is in [diagram.md](diagram.md). The pictures are drawn by [diagrams/source/diagrams.py](diagrams/source/diagrams.py).

## What the sample shows

A small, runnable version of a framework for conformed Gold dimensions:

- **`nb_lib_dimensions`**: the shared function library. Each function does one job: read the business key from config, hash the member and version keys, build SCD Type 2 versions, cut time slices, harmonise two SAP systems, pick a text language, add the -1 / -2 members, link another dimension, run the DQ checks.
- **`nb_template_dimension`**: the template a dimension is copied from. Parameters, a placeholder guard, standard blocks, optional blocks, `FILL IN` blocks and guidance cells to delete in the copy.
- **`nb_dim_country`**: a copy of the template for SAP T005, with the text block switched on (T005T, with text history).
- **`nb_dim_customer`**: a copy of the template for SAP KNA1, with the text block deleted and a link to the country.

The customer dimension carries the country as **its key plus its code** (`CountryKey`, `LAND1`). The country name stays in the country dimension, so the T005T texts and the language rule live there.

## The fake data

`data/` holds SAP-shaped Silver tables: field names from KNA1, T005 and T005T, a `source_system` and a `valid_from` per change row. On purpose:

- a customer number with leading zeros (`0000100023`) and four versions, the last one back to the values of the first;
- a customer in SYS_B only, and a country in SYS_B only;
- blanks (`""`) and NULLs (`NULL`) that SYS_B fills, and ones it cannot fill;
- a row delivered twice, and a row that repeats the version before it;
- a one-time customer with no country (-2) and a customer with an unknown country `XX` (-1);
- country texts in E, D, ES and FR from both systems, one English text left blank, one renamed country.

## Run the tests

From the repository root:

```
.venv\Scripts\python -m pytest samples/conformed-dimensions-scd2/tests
```

The tests load the notebooks with `load_notebook`. A dimension notebook gets the library's functions passed in, as `%run nb_lib_dimensions` does in Fabric. Cells marked `# fabric-only` (reading and writing lakehouse and metadata tables) are skipped locally.

| Test module | Covers |
|---|---|
| `test_dims_keys.py` | Keys from config, member and version keys, prefix, leading zeros, the CSV matching the SQL seed, the template guard |
| `test_dims_scd2.py` | No gaps or overlaps, one current version, repeats, duplicates, empty input, the registered SQL checks |
| `test_dims_reserved_members.py` | -1 vs -2 on optional and mandatory links, the reserved rows |
| `test_dims_harmonise.py` | SYS_A wins, SYS_B fills blank and NULL fields as of each version, one-system codes |
| `test_dims_language.py` | E > D > local, filled beats empty, SYS_A before SYS_B |
| `test_dims_time_slices.py` | Cuts where master or text changes, no cut for a text loaded once |

## What the sample leaves out

- Silver itself: the history columns and the merged A+B Silver copy are taken as given. In a full platform the reserved rows, member key and sort order can come from Silver; the sample builds them in Gold so the whole chain runs in one notebook.
- Master-data-service and planning attributes, and dimensions whose grain is a code list from a master-data service.
- Fact-side link rules (inheriting -1 / -2 through a link, -1 when the looked-up record is missing).
- Orchestration, logging, and a one-off correction run to rekey versions already stored.
