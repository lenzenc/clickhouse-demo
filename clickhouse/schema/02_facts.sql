CREATE TABLE IF NOT EXISTS store_ops.pos_sales
(
    ts DateTime CODEC(Delta, ZSTD(1)),
    store_id UInt16,
    txn_id UInt64,
    sku UInt32,
    dept LowCardinality(String),
    qty UInt8,
    unit_price Float32,
    promo_id UInt32,
    channel LowCardinality(String)
)
ENGINE = MergeTree
PARTITION BY toYYYYMMDD(ts)
ORDER BY (store_id, ts);

CREATE TABLE IF NOT EXISTS store_ops.inventory_events
(
    ts DateTime CODEC(Delta, ZSTD(1)),
    store_id UInt16,
    sku UInt32,
    event_type LowCardinality(String),
    delta Int32
)
ENGINE = MergeTree
PARTITION BY toYYYYMMDD(ts)
ORDER BY (store_id, sku, ts);

-- System on-hand per store and SKU, maintained by materialized view.
CREATE TABLE IF NOT EXISTS store_ops.on_hand
(
    store_id UInt16,
    sku UInt32,
    qty Int64
)
ENGINE = SummingMergeTree
ORDER BY (store_id, sku);

CREATE TABLE IF NOT EXISTS store_ops.fulfillment_events
(
    ts DateTime CODEC(Delta, ZSTD(1)),
    store_id UInt16,
    order_id UInt64,
    stage LowCardinality(String),
    channel LowCardinality(String)
)
ENGINE = MergeTree
PARTITION BY toYYYYMMDD(ts)
ORDER BY (store_id, ts);

-- One row per span, loosely following the OpenTelemetry GenAI conventions.
CREATE TABLE IF NOT EXISTS store_ops.agent_spans
(
    ts DateTime64(3) CODEC(Delta, ZSTD(1)),
    trace_id UInt64,
    span_id UInt16,
    parent_span_id UInt16,
    store_id UInt16,
    associate_id UInt32,
    agent_name LowCardinality(String),
    agent_version LowCardinality(String),
    span_kind LowCardinality(String),
    model LowCardinality(String),
    tool_name LowCardinality(String),
    duration_ms UInt32,
    input_tokens UInt32,
    output_tokens UInt32,
    cached_tokens UInt32,
    cost_usd Float64,
    status LowCardinality(String),
    error_type LowCardinality(String),
    retrieval_score Float32,
    attributes Map(LowCardinality(String), String) DEFAULT map(
        'gen_ai.operation.name', multiIf(span_kind = 'llm', 'chat', span_kind = 'tool', 'execute_tool', 'invoke_agent'),
        'gen_ai.agent.name', toString(agent_name),
        'gen_ai.request.model', toString(model),
        'gen_ai.tool.name', toString(tool_name),
        'retrieval.top_score', if(retrieval_score > 0, toString(round(retrieval_score, 3)), '')),
    INDEX trace_bloom trace_id TYPE bloom_filter(0.01) GRANULARITY 2
)
ENGINE = MergeTree
PARTITION BY toYYYYMMDD(ts)
ORDER BY (agent_name, store_id, ts);

CREATE TABLE IF NOT EXISTS store_ops.agent_conversations
(
    ts DateTime CODEC(Delta, ZSTD(1)),
    trace_id UInt64,
    store_id UInt16,
    associate_id UInt32,
    agent_name LowCardinality(String),
    agent_version LowCardinality(String),
    intent LowCardinality(String),
    question_template LowCardinality(String),
    question_text String,
    sku UInt32,
    resolved UInt8,
    escalated UInt8,
    abandoned UInt8,
    steps UInt8,
    cost_usd Float64,
    latency_ms UInt32
)
ENGINE = MergeTree
PARTITION BY toYYYYMMDD(ts)
ORDER BY (store_id, ts);

-- Injected anomalies, both scripted (seed) and manual (chaos panel).
CREATE TABLE IF NOT EXISTS store_ops.chaos_log
(
    id UInt64,
    kind LowCardinality(String),
    source LowCardinality(String),
    store_id UInt16,
    sku UInt32,
    start_ts DateTime,
    end_ts DateTime,
    description String,
    version UInt64
)
ENGINE = ReplacingMergeTree(version)
ORDER BY id;

-- Simulated-clock watermark: all data has been generated up to sim_ts.
CREATE TABLE IF NOT EXISTS store_ops.sim_state
(
    id UInt8,
    sim_ts Float64,
    seed_start Float64,
    version UInt64
)
ENGINE = ReplacingMergeTree(version)
ORDER BY id;
