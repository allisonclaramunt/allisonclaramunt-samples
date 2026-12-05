# Conformed Gold dimensions and the framework behind them

From my work: rebuilt from the shared Gold layer I designed and built for a manufacturer: conformed dimensions over two SAP source systems, made from one template and a shared function library.

Client code and data are confidential, so every name, number and row here is invented.

This project builds SCD Type 2 Gold dimensions from two SAP source systems with one template, one shared function library and checks that stop a broken load.

### What "conformed Gold dimensions" means

The term comes from **Kimball's framework** for dimensional modelling (Kimball and Ross, *The Data Warehouse Toolkit*, 3rd edition, Ch. 2, p. 51, and Ch. 4, p. 130). Every technique this project takes from the book is listed, with its page, in [Kimball's framework in this project](#kimballs-framework-in-this-project).

- **A dimension** describes the things a business measures: customers, products, plants, countries. Facts (sales, inventory, production hours) point to it.
- **Conformed:** dimensions conform when they have the same column names and the same contents wherever they are used. Kimball's rule is to **build each one once** and **reuse it across every fact table**; they are also called shared, common, master or reference dimensions.
- **Why it matters:** "Country" in the sales report and "Country" in the inventory report are the same rows, so results from separate facts line up on the same rows in one report (Kimball calls this *drilling across*). Every new data product reuses them instead of rebuilding them.
- **Gold** is the business-ready layer of the platform, after raw data (Bronze) and cleaned data (Silver). The conformed dimensions live there, next to the facts.
- **One step further here:** the same customer or plant often exists in **two SAP source systems**. Conforming also means holding it as **one member**, whichever system it came from.

## 1 At a glance

![SCD2 versions and reserved members](diagrams/03_scd2_and_members.svg)

- **One row per version** (Kimball's type 2). The member key (Kimball's durable key) stays the same on every version of a member; the version key (Kimball's surrogate key) is new on every version, even when the values go back to earlier ones.
- **Two reserved rows in every dimension** (Kimball's unknown and not-applicable rows): -1 "Not available" (a value should exist but was not found) and -2 "Not assigned" (the source says there is none). -2 needs evidence from the source; any doubt means -1.
- **Two SAP source systems, one member:** SYS_A wins, SYS_B fills empty fields, version by version (Kimball's survivorship).
- **A small, runnable framework:** two dimension notebooks copied from one template, one shared library, and the key flags and registered checks in control tables (rows in a metadata database that tell the pipelines what to do).

## 2 Architecture

![The framework](diagrams/01_framework.svg)

- **`nb_lib_dimensions`**: the shared function library, loaded with `%run`. Each function does one job: read the business key from the control table, hash the member and version keys, build SCD Type 2 versions, cut time slices, harmonise two SAP source systems, pick a text language, add the -1 / -2 members, link another dimension, run the DQ checks.
- **`nb_template_dimension`**: the template a dimension is copied from. Parameters, a placeholder guard, standard blocks, optional blocks, `FILL IN` blocks and guidance cells to delete in the copy.
- **`nb_dim_country`** is a copy for SAP T005, with the text block switched on (T005T, with text history). It runs first. **`nb_dim_customer`** is a copy for SAP KNA1, with the text block deleted and a link to the country.
- **Key plus code:** the customer dimension carries the country as its key plus its code (`CountryKey`, `LAND1`), Kimball's outrigger. The country name stays in the country dimension, so the T005T texts and the language rule live there.

The Mermaid version is in [diagram.md](diagram.md). The pictures are drawn by [diagrams/source/diagrams.py](diagrams/source/diagrams.py).

## 3 How a run works

![The build steps](diagrams/02_build_steps.svg)

- **Nine steps, in this order:** guard, key from the control table, versions per system, combine the systems, text (optional), links, finish, checks, write.
- **Two stops:** a copy that still holds a `<placeholder>` stops at step 1; a failed structural check stops the load before the write, so Gold keeps the last load.
- **Warnings do not stop:** a link code that is not found only warns (`check_link_found`).
- **After the load,** the platform's DQ engine runs the same three stop rules again from `meta.dq_check`.

## 4 Data model and control tables

![The data model](diagrams/04_data_model.svg)

- **`meta.column_map`** flags the SAP key fields with `is_key = 'X'`. The library drops the client (MANDT) and the language (SPRAS); the one field left is the member's code (KUNNR, LAND1). Several fields left need a `declared_code`.
- **Silver** holds one table per SAP table and system, one row per change with its `valid_from`. **Gold** holds `dim_country` and `dim_customer`: member key, version key, the code, the SAP fields, `valid_from` / `valid_to` / `is_current`, and the -1 and -2 rows.
- **`meta.dq_check`** registers three stop rules per dimension: one current version, no gaps or overlaps, a unique version key. Each `check_sql` returns the failing rows; a check passes when it returns none.

## 5 Key logic

![Harmonising two SAP source systems](diagrams/07_harmonise.svg)

- **Field by field:** for a code that means the same in both systems, SYS_A wins and SYS_B fills NULL or blank fields with the SYS_B value valid at that time. A code found in one system only keeps that system's row.
- **Different meaning per system** (plants, company codes): the codes are kept apart with a prefix, `A-1000` and `B-1000` (optional block A of the template).

![Text language](diagrams/08_text_language.svg)

- **Text language:** a filled text first, then English, German, the local language; within a language SYS_A before SYS_B.
- **Text history** only when the business asks for it: versions are cut where the name changes, and a text loaded once adds no cut.
- **Links** (diagram in section 1): an empty code is -2 on an optional link and -1 on a mandatory one; a code that is not found is -1.

## 6 Folder map

![The folder map](diagrams/05_folder_map.svg)

- `fabric/` holds the four notebooks in Fabric git format; `sql/` the two control tables with their seed rows; `data/` the fake Silver tables; `tests/` the pytest modules.
- `data/meta_column_map.csv` stays in step with the seed rows of `sql/01_meta_column_map.sql`; a test compares them.

## 7 How it is tested

![The tests](diagrams/06_tests.svg)

From the repository root:

```
.venv\Scripts\python -m pytest projects/conformed-dimensions-scd2/tests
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
| `test_dims_keys.py` | Keys from the control table, member and version keys, prefix, leading zeros, the CSV matching the SQL seed, the template guard |
| `test_dims_scd2.py` | No gaps or overlaps, one current version, repeats, duplicates, empty input, the registered SQL checks |
| `test_dims_reserved_members.py` | -1 vs -2 on optional and mandatory links, the reserved rows |
| `test_dims_harmonise.py` | SYS_A wins, SYS_B fills blank and NULL fields as of each version, one-system codes |
| `test_dims_language.py` | E > D > local, filled beats empty, SYS_A before SYS_B |
| `test_dims_time_slices.py` | Cuts where master or text changes, no cut for a text loaded once |

## Kimball's framework in this project

The design follows Kimball and Ross, *The Data Warehouse Toolkit*, 3rd edition (Wiley, 2013). Each row names the technique, where this project applies it and the passage it rests on. All the book references of the portfolio are in [KIMBALL_REFERENCES.md](../../KIMBALL_REFERENCES.md).

| Technique | Where in this project | The Data Warehouse Toolkit (3rd ed.) |
|---|---|---|
| Conformed dimensions | `dim_country` and `dim_customer` are built once, with the same columns and contents for every fact that reads them | Ch. 2, p. 51: "...defined once in collaboration with the business's data governance representatives, are reused across fact tables..."; built once and its other names: Ch. 4, p. 130 |
| Drilling across | The reason to conform: facts of different data products line up on the same country and customer rows | Ch. 2, p. 51: "...row headers of each query consist of identical conformed attributes." |
| Surrogate keys | `version_key`, one per version, the key a fact points to. Hashed from the member key and the version start instead of a sequence integer, so a rerun gives the same keys without a key store: a deliberate deviation from the integer keys of Ch. 19, p. 469 | Ch. 2, p. 46: "...DW/BI system needs to claim control of the primary keys of all dimensions..." |
| Durable key | `member_key`, the same on every version of a member; a code that means the same in both SAP source systems gives one member | Ch. 2, p. 47: "...the durable key never changes." |
| Slowly changing dimension type 2 | `build_scd2_versions`: a change adds a new row, a row that repeats the one before it adds none. The library plays the SCD manager of ETL subsystem 9 (Ch. 19, p. 464) | Ch. 2, p. 54: "Type 2 changes add a new row in the dimension with the updated attribute values." |
| Row effective and expiration dates, current row indicator | `valid_from`, `valid_to` and `is_current`, with the checks for no gaps, no overlaps and one current version | Ch. 2, p. 54: the three columns every type 2 row needs |
| Unknown and not-applicable rows | -1 "Not available" and -2 "Not assigned" in every dimension, so a link is never NULL | Ch. 2, p. 42: "...a default row (and surrogate key) representing the unknown or not applicable condition."; the same idea for attributes: Ch. 2, p. 48 |
| Outrigger dimension | `dim_customer` carries `CountryKey` plus `LAND1`; the country name stays in `dim_country` | Ch. 2, p. 50: "A dimension can contain a reference to another dimension table." |
| Conforming and survivorship (ETL subsystems 7 and 8) | `harmonise_systems`: one member from both SAP source systems, SYS_A wins and SYS_B fills empty fields | Ch. 19, p. 461: "...the priority sequence for column values from all possible source systems..." |
| Data quality screens (ETL subsystem 4) | The structural checks before the write; a failure halts the load, one of the three responses the book lists (p. 458) | Ch. 19, p. 457: "Each quality screen is a test." |

## 8 What it does not cover

- **Silver itself:** the history columns and the merged A+B Silver copy are taken as given. In a full platform the reserved rows, member key and sort order can come from Silver; this project builds them in Gold so the whole chain runs in one notebook.
- **Other sources:** master-data-service and planning attributes, and dimensions whose grain is a code list from a master-data service.
- **Fact-side link rules:** inheriting -1 / -2 through a link, and -1 when the looked-up record is missing.
- **Operations:** orchestration, logging, and a one-off correction run to rekey versions already stored.
