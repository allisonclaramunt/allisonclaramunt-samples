-- The metadata tables the column-mapping procedure reads and writes (sqldb_meta, schema meta).
-- Two driver tables can register a source table: the batch driver and the intraday driver.

-- Batch driver: one row per source table loaded by a scheduled batch pipeline
CREATE TABLE meta.load_table (
    load_id          INT           NOT NULL PRIMARY KEY,
    source_system    VARCHAR(10)   NOT NULL,   -- SYS_A, SYS_B
    source_table     VARCHAR(30)   NOT NULL,   -- KNA1, VBAK, AFKO, ...
    load_mode        VARCHAR(10)   NOT NULL,   -- FULL, DELTA
    row_filter       VARCHAR(400)  NOT NULL DEFAULT '',   -- must stay empty (rule LAY-01)
    owner_pipeline   VARCHAR(100)  NOT NULL,
    is_active        BIT           NOT NULL DEFAULT 1
);

-- Intraday driver: one row per source table loaded every few minutes by change capture
CREATE TABLE meta.load_table_intraday (
    intraday_id       INT           NOT NULL PRIMARY KEY,
    source_system     VARCHAR(10)   NOT NULL,
    source_table      VARCHAR(30)   NOT NULL,   -- AFRU, AFKO, ...
    interval_minutes  INT           NOT NULL,
    owner_pipeline    VARCHAR(100)  NOT NULL,
    is_active         BIT           NOT NULL DEFAULT 1
);

-- Column catalogue of the sources, read from the source data dictionary
CREATE TABLE meta.source_column (
    source_system    VARCHAR(10)   NOT NULL,
    source_table     VARCHAR(30)   NOT NULL,
    column_name      VARCHAR(30)   NOT NULL,   -- AUFNR, RUECK, ...
    column_text      VARCHAR(100)  NOT NULL DEFAULT '',   -- "Order number"; blank when the dictionary has none
    column_position  INT           NOT NULL,
    PRIMARY KEY (source_system, source_table, column_name)
);

-- Column map: the Silver name of every source column. Silver views are generated from it.
CREATE TABLE meta.column_map (
    map_id              INT IDENTITY(1, 1) NOT NULL PRIMARY KEY,
    source_system       VARCHAR(10)   NOT NULL,
    source_table        VARCHAR(30)   NOT NULL,
    source_column       VARCHAR(30)   NOT NULL,
    destination_column  VARCHAR(128)  NOT NULL,
    column_position     INT           NOT NULL,
    created_at          DATETIME2(0)  NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT uq_column_map UNIQUE (source_system, source_table, source_column)
);
