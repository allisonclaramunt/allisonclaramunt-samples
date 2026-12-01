# Sample: conformed Gold dimensions and the framework behind them

Builds SCD Type 2 Gold dimensions from two SAP systems with one template, one shared function library and checks that stop a broken load.

A self-contained sample of a pattern I use in Microsoft Fabric data platforms. All names and data are fictitious.

## 1 At a glance

![SCD2 versions and reserved members](diagrams/03_scd2_and_members.svg)

- **One row per version.** The member key stays the same on every version of a member; the version key is new on every version, even when the values go back to earlier ones.
- **Two reserved rows in every dimension:** -1 "Not available" (a value should exist but was not found) and -2 "Not assigned" (the source says there is none). -2 needs evidence from the source; any doubt means -1.
- **Two SAP systems, one member:** SYS_A wins, SYS_B fills empty fields, version by version.
- **A small, runnable framework:** two dimension notebooks copied from one template, one shared library, and the key config and registered checks in the metadata database.

## 2 Architecture

![The framework](diagrams/01_framework.svg)

- **`nb_lib_dimensions`**: the shared function library, loaded with `%run`. Each function does one job: read the business key from config, hash the member and version keys, build SCD Type 2 versions, cut time slices, harmonise two SAP systems, pick a text language, add the -1 / -2 members, link another dimension, run the DQ checks.
- **`nb_template_dimension`**: the template a dimension is copied from. Parameters, a placeholder guard, standard blocks, optional blocks, `FILL IN` blocks and guidance cells to delete in the copy.
- **`nb_dim_country`** is a copy for SAP T005, with the text block switched on (T005T, with text history). It runs first. **`nb_dim_customer`** is a copy for SAP KNA1, with the text block deleted and a link to the country.
- **Key plus code:** the customer dimension carries the country as its key plus its code (`CountryKey`, `LAND1`). The country name stays in the country dimension, so the T005T texts and the language rule live there.

The Mermaid version is in [diagram.md](diagram.md). The pictures are drawn by [diagrams/source/diagrams.py](diagrams/source/diagrams.py).

## 3 How a run works

![The build steps](diagrams/02_build_steps.svg)

- **Nine steps, in this order:** guard, key from config, versions per system, combine the systems, text (optional), links, finish, checks, write.
- **Two stops:** a copy that still holds a `<placeholder>` stops at step 1; a failed structural check stops the load before the write, so Gold keeps the last load.
- **Warnings do not stop:** a link code that is not found only warns (`check_link_found`).
- **After the load,** the platform's DQ engine runs the same three stop rules again from `meta.dq_check`.

## 4 Data model and configuration

![The data model](diagrams/04_data_model.svg)

- **`meta.column_map`** flags the SAP key fields with `is_key = 'X'`. The library drops the client (MANDT) and the language (SPRAS); the one field left is the member's code (KUNNR, LAND1). Several fields left need a `declared_code`.
- **Silver** holds one table per SAP table and system, one row per change with its `valid_from`. **Gold** holds `dim_country` and `dim_customer`: member key, version key, the code, the SAP fields, `valid_from` / `valid_to` / `is_current`, and the -1 and -2 rows.
- **`meta.dq_check`** registers three stop rules per dimension: one current version, no gaps or overlaps, a unique version key. Each `check_sql` returns the failing rows; a check passes when it returns none.

## 5 Key logic

![Harmonising two systems](diagrams/07_harmonise.svg)

- **Field by field:** for a code that means the same in both systems, SYS_A wins and SYS_B fills NULL or blank fields with the SYS_B value valid at that time. A code found in one system only keeps that system's row.
- **Different meaning per system** (plants, company codes): the codes are kept apart with a prefix, `A-1000` and `B-1000` (optional block A of the template).

![Text language](diagrams/08_text_language.svg)

- **Text language:** a filled text first, then English, German, the local language; within a language SYS_A before SYS_B.
- **Text history** only when the business asks for it: versions are cut where the name changes, and a text loaded once adds no cut.
- **Links** (diagram in section 1): an empty code is -2 on an optional link and -1 on a mandatory one; a code that is not found is -1.

## 6 Folder map

![The folder map](diagrams/05_folder_map.svg)

- `fabric/` holds the four notebooks in Fabric git format; `sql/` the two metadata tables with their seed rows; `data/` the fake Silver tables; `tests/` the pytest modules.
- `data/meta_column_map.csv` stays in step with the seed rows of `sql/01_meta_column_map.sql`; a test compares them.

## 7 How it is tested

![The tests](diagrams/06_tests.svg)

From the repository root:

```
.venv\Scripts\python -m pytest samples/conformed-dimensions-scd2/tests
```

- **Notebooks run locally:** the tests load the notebooks with `load_notebook`. A dimension notebook gets the library's functions passed in, as `%run nb_lib_dimensions` does in Fabric. Cells marked `# fabric-only` (reading and writing lakehouse and metadata tables) are skipped locally.
- **The fake data:** `data/` holds SAP-shaped Silver tables: field names from KNA1, T005 and T005T, a `source_system` and a `valid_from` per change row. On purpose:
  - a customer number with leading zeros (`0000100023`) and four versions, the last one back to the values of the first;
  - a customer in SYS_B only, and a country in SYS_B only;
  - blanks (`""`) and NULLs (`NULL`) that SYS_B fills, and ones it cannot fill;
  - a row delivered twice, and a row that repeats the version before it;
  - a one-time customer with no country (-2) and a customer with an unknown country `XX` (-1);
  - country texts in E, D, ES and FR from both systems, one English text left blank, one renamed country.

| Test module | Covers |
|---|---|
| `test_dims_keys.py` | Keys from config, member and version keys, prefix, leading zeros, the CSV matching the SQL seed, the template guard |
| `test_dims_scd2.py` | No gaps or overlaps, one current version, repeats, duplicates, empty input, the registered SQL checks |
| `test_dims_reserved_members.py` | -1 vs -2 on optional and mandatory links, the reserved rows |
| `test_dims_harmonise.py` | SYS_A wins, SYS_B fills blank and NULL fields as of each version, one-system codes |
| `test_dims_language.py` | E > D > local, filled beats empty, SYS_A before SYS_B |
| `test_dims_time_slices.py` | Cuts where master or text changes, no cut for a text loaded once |

## 8 What it does not cover

- **Silver itself:** the history columns and the merged A+B Silver copy are taken as given. In a full platform the reserved rows, member key and sort order can come from Silver; the sample builds them in Gold so the whole chain runs in one notebook.
- **Other sources:** master-data-service and planning attributes, and dimensions whose grain is a code list from a master-data service.
- **Fact-side link rules:** inheriting -1 / -2 through a link, and -1 when the looked-up record is missing.
- **Operations:** orchestration, logging, and a one-off correction run to rekey versions already stored.
