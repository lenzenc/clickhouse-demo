CREATE DATABASE IF NOT EXISTS store_ops;

CREATE TABLE IF NOT EXISTS store_ops.stores
(
    store_id UInt16,
    name String,
    city LowCardinality(String),
    state LowCardinality(String),
    region LowCardinality(String),
    lat Float32,
    lon Float32,
    tz_offset Int8,
    size Float32,
    associates UInt16
) ENGINE = MergeTree ORDER BY store_id;

CREATE TABLE IF NOT EXISTS store_ops.products
(
    sku UInt32,
    name String,
    dept LowCardinality(String),
    price Float32
) ENGINE = MergeTree ORDER BY sku;

CREATE DICTIONARY IF NOT EXISTS store_ops.store_dict
(
    store_id UInt16, name String, city String, state String, region String,
    lat Float32, lon Float32, tz_offset Int8, size Float32, associates UInt16
)
PRIMARY KEY store_id
SOURCE(CLICKHOUSE(TABLE 'stores' DB 'store_ops' USER '{user}' PASSWORD '{password}'))
LAYOUT(FLAT())
LIFETIME(MIN 300 MAX 600);

CREATE DICTIONARY IF NOT EXISTS store_ops.product_dict
(
    sku UInt32, name String, dept String, price Float32
)
PRIMARY KEY sku
SOURCE(CLICKHOUSE(TABLE 'products' DB 'store_ops' USER '{user}' PASSWORD '{password}'))
LAYOUT(FLAT())
LIFETIME(MIN 300 MAX 600);
