-- pos_sales -> inventory_events -> on_hand (cascading materialized views)
CREATE MATERIALIZED VIEW IF NOT EXISTS store_ops.pos_to_inventory_mv TO store_ops.inventory_events AS
SELECT ts, store_id, sku, 'sale' AS event_type, -toInt32(qty) AS delta
FROM store_ops.pos_sales;

CREATE MATERIALIZED VIEW IF NOT EXISTS store_ops.on_hand_mv TO store_ops.on_hand AS
SELECT store_id, sku, sum(delta) AS qty
FROM store_ops.inventory_events
GROUP BY store_id, sku;

CREATE TABLE IF NOT EXISTS store_ops.sales_1m
(
    minute DateTime,
    store_id UInt16,
    revenue SimpleAggregateFunction(sum, Float64),
    units SimpleAggregateFunction(sum, UInt64),
    txns AggregateFunction(uniq, UInt64)
)
ENGINE = AggregatingMergeTree
PARTITION BY toYYYYMMDD(minute)
ORDER BY (minute, store_id);

CREATE MATERIALIZED VIEW IF NOT EXISTS store_ops.sales_1m_mv TO store_ops.sales_1m AS
SELECT toStartOfMinute(ts) AS minute, store_id,
       sum(qty * toFloat64(unit_price)) AS revenue,
       sum(toUInt64(qty)) AS units,
       uniqState(txn_id) AS txns
FROM store_ops.pos_sales
GROUP BY minute, store_id;

-- Daily line count and last sale per store/SKU: drives phantom out-of-stock detection.
CREATE TABLE IF NOT EXISTS store_ops.sku_daily
(
    day Date,
    store_id UInt16,
    sku UInt32,
    lines SimpleAggregateFunction(sum, UInt64),
    last_ts SimpleAggregateFunction(max, DateTime)
)
ENGINE = AggregatingMergeTree
ORDER BY (day, store_id, sku);

CREATE MATERIALIZED VIEW IF NOT EXISTS store_ops.sku_daily_mv TO store_ops.sku_daily AS
SELECT toDate(ts) AS day, store_id, sku, count() AS lines, max(ts) AS last_ts
FROM store_ops.pos_sales
GROUP BY day, store_id, sku;

CREATE TABLE IF NOT EXISTS store_ops.agent_1m
(
    minute DateTime,
    agent_name LowCardinality(String),
    agent_version LowCardinality(String),
    span_kind LowCardinality(String),
    model LowCardinality(String),
    tool_name LowCardinality(String),
    calls SimpleAggregateFunction(sum, UInt64),
    errors SimpleAggregateFunction(sum, UInt64),
    input_tokens SimpleAggregateFunction(sum, UInt64),
    output_tokens SimpleAggregateFunction(sum, UInt64),
    cached_tokens SimpleAggregateFunction(sum, UInt64),
    cost_usd SimpleAggregateFunction(sum, Float64),
    duration AggregateFunction(quantilesTDigest(0.5, 0.95, 0.99), UInt32)
)
ENGINE = AggregatingMergeTree
PARTITION BY toYYYYMMDD(minute)
ORDER BY (minute, agent_name, agent_version, span_kind, model, tool_name);

CREATE MATERIALIZED VIEW IF NOT EXISTS store_ops.agent_1m_mv TO store_ops.agent_1m AS
SELECT toStartOfMinute(toDateTime(ts)) AS minute, agent_name, agent_version, span_kind, model, tool_name,
       count() AS calls,
       countIf(status = 'error') AS errors,
       sum(toUInt64(input_tokens)) AS input_tokens,
       sum(toUInt64(output_tokens)) AS output_tokens,
       sum(toUInt64(cached_tokens)) AS cached_tokens,
       sum(cost_usd) AS cost_usd,
       quantilesTDigestState(0.5, 0.95, 0.99)(duration_ms) AS duration
FROM store_ops.agent_spans
GROUP BY minute, agent_name, agent_version, span_kind, model, tool_name;
