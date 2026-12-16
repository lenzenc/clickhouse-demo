"""Every dashboard tile is one SQL statement. {now:UInt32} is the simulated clock."""
from dataclasses import dataclass

SLA_MINUTES = 75
PHANTOM_EXPECTED = 14  # sales we'd expect during the silence before flagging an item

NOW = "toDateTime({now:UInt32})"


@dataclass
class Tile:
    sql: str
    raw: str | None = None  # same answer from the raw table, to show what the rollup saves
    slow: bool = False      # refreshed less often


def _phantom(store_filter: str = "") -> str:
    return f"""
WITH {NOW} AS now,
traffic AS (  -- running unit count per store, so "traffic since last sale" is one ASOF JOIN
    SELECT store_id, minute, sum(u) OVER (PARTITION BY store_id ORDER BY minute) AS cum
    FROM (SELECT store_id, minute, sum(units) AS u FROM store_ops.sales_1m
          WHERE minute >= now - INTERVAL 2 DAY AND minute <= now {store_filter} GROUP BY store_id, minute)
),
store_rate AS (
    SELECT store_id, sum(units) / 7 AS daily_units, sumIf(units, minute >= now - INTERVAL 2 DAY) AS units_2d
    FROM store_ops.sales_1m WHERE minute >= now - INTERVAL 7 DAY AND minute <= now {store_filter}
    GROUP BY store_id
),
candidates AS (
    SELECT store_id, sku, sumIf(lines, day < toDate(now)) / 7 AS daily_lines, max(last_ts) AS last_sale
    FROM store_ops.sku_daily WHERE day >= toDate(now) - 7 {store_filter}
    GROUP BY store_id, sku
    HAVING daily_lines >= 20 AND last_sale < now - INTERVAL 10 MINUTE
       AND daily_lines * dateDiff('second', last_sale, now) * 3 / 86400 >= {PHANTOM_EXPECTED}
),
silent AS (
    SELECT c.store_id AS store_id, c.sku AS sku, c.last_sale AS last_sale,
           c.daily_lines * (r.units_2d - t.cum) / r.daily_units AS expected_sales
    FROM candidates AS c
    ASOF JOIN traffic AS t ON c.store_id = t.store_id AND toStartOfMinute(c.last_sale) >= t.minute
    INNER JOIN store_rate AS r ON r.store_id = c.store_id
    WHERE expected_sales >= {PHANTOM_EXPECTED}
),
stock AS (
    SELECT store_id, sku, sum(qty) AS on_hand FROM store_ops.on_hand
    WHERE (store_id, sku) IN (SELECT store_id, sku FROM silent) GROUP BY store_id, sku
)
SELECT s.store_id AS store_id, s.sku AS sku,
       dictGet('store_ops.store_dict', 'name', s.store_id) AS store,
       dictGet('store_ops.product_dict', 'name', s.sku) AS product,
       dateDiff('minute', s.last_sale, now) AS silent_minutes,
       round(s.expected_sales, 1) AS expected_sales, h.on_hand AS on_hand,
       round(s.expected_sales * dictGet('store_ops.product_dict', 'price', s.sku), 0) AS lost_revenue
FROM silent AS s INNER JOIN stock AS h ON h.store_id = s.store_id AND h.sku = s.sku
WHERE h.on_hand > 0
ORDER BY expected_sales DESC
LIMIT 50"""


def _orders(hours: int, store_filter: str = "") -> str:
    return f"""
    SELECT store_id, order_id, any(channel) AS order_channel,
           minIf(ts, stage = 'placed') AS placed, minIf(ts, stage = 'picked') AS picked,
           minIf(ts, stage = 'staged') AS staged
    FROM store_ops.fulfillment_events
    WHERE ts > {NOW} - INTERVAL {hours} HOUR AND ts <= {NOW} {store_filter}
    GROUP BY store_id, order_id
    HAVING toUnixTimestamp(placed) > 0"""


_IS_OPEN = "toUnixTimestamp(staged) = 0"
_IS_LATE = f"dateDiff('minute', placed, if({_IS_OPEN}, {NOW}, staged)) > {SLA_MINUTES}"


def _sales_chart(source: str, time_col: str, value: str, store_filter: str = "") -> str:
    return f"""
WITH {NOW} AS now, toStartOfFiveMinutes(now) AS upto, upto - INTERVAL 6 HOUR AS since
SELECT toUnixTimestamp(toStartOfFiveMinutes({time_col}) + if({time_col} < since - INTERVAL 1 DAY, 604800, 0)) AS t,
       if(countIf({time_col} >= since) = 0, NULL, round(sumIf({value}, {time_col} >= since) / 5)) AS current,
       round(sumIf({value}, {time_col} < since - INTERVAL 1 DAY) / 5) AS last_week
FROM store_ops.{source}
WHERE (({time_col} >= since AND {time_col} < upto)
    OR ({time_col} >= since - INTERVAL 7 DAY AND {time_col} < upto - INTERVAL 7 DAY + INTERVAL 30 MINUTE))
    {store_filter}
GROUP BY t ORDER BY t"""


ONE_STORE = "AND store_id = {store:UInt16}"

TILES: dict[str, Tile] = {
    # ---------------------------------------------------------------- fleet
    "kpis": Tile(f"""
WITH {NOW} AS now, toStartOfMinute(now) AS m
SELECT s.sales_per_min, s.sales_per_min_last_week, c.convos_per_min, c.resolution_rate,
       c.cost_per_resolved, a.p95_ms, o.late_orders
FROM
  (SELECT sumIf(revenue, minute >= m - INTERVAL 10 MINUTE) / 10 AS sales_per_min,
          sumIf(revenue, minute < m - INTERVAL 1 DAY) / 10 AS sales_per_min_last_week
   FROM store_ops.sales_1m
   WHERE (minute >= m - INTERVAL 10 MINUTE AND minute < m)
      OR (minute >= m - INTERVAL 7 DAY - INTERVAL 10 MINUTE AND minute < m - INTERVAL 7 DAY)) AS s,
  (SELECT count() / 30 AS convos_per_min, avg(resolved) AS resolution_rate,
          sum(cost_usd) / nullIf(sum(resolved), 0) AS cost_per_resolved
   FROM store_ops.agent_conversations WHERE ts > now - INTERVAL 30 MINUTE AND ts <= now) AS c,
  (SELECT quantilesTDigestMerge(0.5, 0.95, 0.99)(duration)[2] AS p95_ms
   FROM store_ops.agent_1m WHERE span_kind = 'agent' AND minute > m - INTERVAL 15 MINUTE AND minute <= m) AS a,
  (SELECT countIf({_IS_OPEN} AND {_IS_LATE}) AS late_orders FROM ({_orders(8)})) AS o"""),

    "sales_chart": Tile(_sales_chart("sales_1m", "minute", "revenue"),
                        raw=_sales_chart("pos_sales", "ts", "qty * toFloat64(unit_price)")),

    "store_health": Tile(f"""
WITH {NOW} AS now
SELECT d.store_id AS store_id, d.name AS name, d.lat AS lat, d.lon AS lon,
       o.open_late AS open_late, o.open_orders AS open_orders,
       c.unresolved_rate AS unresolved_rate, c.conversations AS conversations, s.revenue AS revenue
FROM store_ops.stores AS d
LEFT JOIN (SELECT store_id, countIf({_IS_OPEN} AND {_IS_LATE}) AS open_late, countIf({_IS_OPEN}) AS open_orders
           FROM ({_orders(8)}) GROUP BY store_id) AS o ON o.store_id = d.store_id
LEFT JOIN (SELECT store_id, 1 - avg(resolved) AS unresolved_rate, count() AS conversations
           FROM store_ops.agent_conversations
           WHERE ts > now - INTERVAL 30 MINUTE AND ts <= now GROUP BY store_id) AS c ON c.store_id = d.store_id
LEFT JOIN (SELECT store_id, sum(revenue) AS revenue FROM store_ops.sales_1m
           WHERE minute > now - INTERVAL 1 HOUR AND minute <= now GROUP BY store_id) AS s ON s.store_id = d.store_id
ORDER BY store_id"""),

    "chaos_feed": Tile(f"""
SELECT kind, source, description, toUnixTimestamp(start_ts) AS start, toUnixTimestamp(end_ts) AS end,
       end_ts > {NOW} AS active
FROM store_ops.chaos_log FINAL
WHERE start_ts <= {NOW} AND NOT (source = 'scripted' AND kind IN ('freeze_sku', 'understaffed'))
ORDER BY start_ts DESC LIMIT 20"""),

    # ---------------------------------------------------------------- agents
    "latency_chart": Tile(f"""
SELECT toUnixTimestamp(toStartOfInterval(minute, INTERVAL 2 MINUTE)) AS t,
       quantilesTDigestMerge(0.5, 0.95, 0.99)(duration) AS q, q[1] AS p50, q[2] AS p95, q[3] AS p99
FROM store_ops.agent_1m
WHERE span_kind = 'agent' AND minute > {NOW} - INTERVAL 2 HOUR AND minute <= {NOW}
GROUP BY t ORDER BY t""", raw=f"""
SELECT toUnixTimestamp(toStartOfInterval(toDateTime(ts), INTERVAL 2 MINUTE)) AS t,
       quantilesTDigest(0.5, 0.95, 0.99)(duration_ms) AS q, q[1] AS p50, q[2] AS p95, q[3] AS p99
FROM store_ops.agent_spans
WHERE span_kind = 'agent' AND ts > {NOW} - INTERVAL 2 HOUR AND ts <= {NOW}
GROUP BY t ORDER BY t"""),

    "model_latency": Tile(f"""
SELECT agent_name, model, sum(calls) AS llm_calls,
       quantilesTDigestMerge(0.5, 0.95, 0.99)(duration) AS q, q[1] AS p50, q[2] AS p95, q[3] AS p99,
       sum(cached_tokens) / sum(input_tokens) AS cache_hit_rate, sum(cost_usd) AS cost
FROM store_ops.agent_1m
WHERE span_kind = 'llm' AND minute > {NOW} - INTERVAL 30 MINUTE AND minute <= {NOW}
GROUP BY agent_name, model ORDER BY agent_name"""),

    "cost_chart": Tile(f"""
SELECT toUnixTimestamp(toStartOfInterval(minute, INTERVAL 2 MINUTE)) AS t, model,
       sum(cost_usd) / 2 AS cost_per_min, sum(input_tokens + output_tokens) / 2 AS tokens_per_min,
       sum(cached_tokens) / sum(input_tokens) AS cache_hit_rate
FROM store_ops.agent_1m
WHERE span_kind = 'llm' AND minute >= toStartOfInterval({NOW}, INTERVAL 2 MINUTE) - INTERVAL 2 HOUR
  AND minute < toStartOfInterval({NOW}, INTERVAL 2 MINUTE)
GROUP BY t, model ORDER BY t, model"""),

    "tool_errors": Tile(f"""
SELECT toUnixTimestamp(toStartOfInterval(minute, INTERVAL 2 MINUTE)) AS t, tool_name,
       sum(errors) / sum(calls) AS error_rate
FROM store_ops.agent_1m
WHERE span_kind = 'tool' AND minute > {NOW} - INTERVAL 2 HOUR AND minute <= {NOW}
GROUP BY t, tool_name ORDER BY t, tool_name"""),

    "tool_versions": Tile(f"""
SELECT tool_name, agent_name, agent_version, sum(calls) AS tool_calls, sum(errors) / sum(calls) AS error_rate
FROM store_ops.agent_1m
WHERE span_kind = 'tool' AND minute > {NOW} - INTERVAL 15 MINUTE AND minute <= {NOW}
GROUP BY tool_name, agent_name, agent_version
ORDER BY error_rate DESC LIMIT 10"""),

    "unanswered": Tile(f"""
WITH {NOW} AS now
SELECT intent, question_template,
       countIf(ts > now - INTERVAL 1 HOUR) AS last_hour,
       countIf(ts <= now - INTERVAL 1 HOUR) AS hour_before,
       anyIf(question_text, ts > now - INTERVAL 1 HOUR) AS example,
       topKIf(1)(store_id, ts > now - INTERVAL 1 HOUR)[1] AS top_store
FROM store_ops.agent_conversations
WHERE resolved = 0 AND ts > now - INTERVAL 2 HOUR AND ts <= now
GROUP BY intent, question_template
ORDER BY last_hour DESC LIMIT 10"""),

    "runaway": Tile(f"""
SELECT toString(trace_id) AS trace_id, toUnixTimestamp(ts) AS t, store_id, agent_name, agent_version,
       steps AS tool_calls, latency_ms, cost_usd, question_text
FROM store_ops.agent_conversations
WHERE steps >= 10 AND ts > {NOW} - INTERVAL 6 HOUR AND ts <= {NOW}
ORDER BY ts DESC LIMIT 15"""),

    # ---------------------------------------------------------------- store ops
    "phantom": Tile(_phantom()),

    "funnel": Tile(f"""
SELECT order_channel, countIf(level >= 1) AS placed, countIf(level >= 2) AS picking,
       countIf(level >= 3) AS picked, countIf(level >= 4) AS staged, countIf(level >= 5) AS handed_off
FROM (
    SELECT order_id, any(channel) AS order_channel,
           windowFunnel(28800)(ts, stage = 'placed', stage = 'picking', stage = 'picked',
                               stage = 'staged', stage = 'handed_off') AS level
    FROM store_ops.fulfillment_events
    WHERE ts > {NOW} - INTERVAL 6 HOUR AND ts <= {NOW}
    GROUP BY order_id
    HAVING minIf(ts, stage = 'placed') BETWEEN {NOW} - INTERVAL 5 HOUR AND {NOW} - INTERVAL 1 HOUR
)
GROUP BY order_channel ORDER BY order_channel"""),

    "sla": Tile(f"""
SELECT store_id, dictGet('store_ops.store_dict', 'name', store_id) AS store,
       countIf({_IS_OPEN}) AS open_orders,
       countIf({_IS_OPEN} AND {_IS_LATE}) AS open_late,
       countIf({_IS_LATE}) / count() AS late_rate,
       maxIf(dateDiff('minute', placed, {NOW}), {_IS_OPEN}) AS oldest_minutes
FROM ({_orders(4)})
GROUP BY store_id
ORDER BY open_late DESC LIMIT 10"""),

    "promo": Tile(f"""
WITH {NOW} AS now, toStartOfFifteenMinutes(now) AS upto,
promo AS (
    SELECT sku, start_ts, description FROM store_ops.chaos_log FINAL
    WHERE kind = 'promo' AND start_ts <= now AND end_ts > now ORDER BY start_ts DESC LIMIT 1
)
SELECT toUnixTimestamp(toStartOfFifteenMinutes(p.ts) + if(p.ts < upto - INTERVAL 1 DAY, 604800, 0)) AS t,
       (SELECT description FROM promo) AS description,
       (SELECT toUnixTimestamp(start_ts) FROM promo) AS promo_start,
       sumIf(p.qty, p.ts > upto - INTERVAL 1 DAY) AS units,
       sumIf(p.qty, p.ts <= upto - INTERVAL 1 DAY) AS units_last_week
FROM store_ops.pos_sales AS p
WHERE p.sku = (SELECT sku FROM promo)
  AND ((p.ts >= upto - INTERVAL 8 HOUR AND p.ts < upto)
    OR (p.ts >= upto - INTERVAL 7 DAY - INTERVAL 8 HOUR AND p.ts < upto - INTERVAL 7 DAY))
GROUP BY t ORDER BY t"""),

    # ---------------------------------------------------------------- adoption vs outcomes
    "adoption": Tile(f"""
WITH {NOW} AS now,
picks AS (
    SELECT store_id, median(dateDiff('second', placed, picked)) / 60 AS pick_minutes, count() AS orders
    FROM (SELECT store_id, order_id, minIf(ts, stage = 'placed') AS placed, minIf(ts, stage = 'picked') AS picked
          FROM store_ops.fulfillment_events WHERE ts > now - INTERVAL 7 DAY AND ts <= now
          GROUP BY store_id, order_id
          HAVING toUnixTimestamp(placed) > 0 AND toUnixTimestamp(picked) > 0)
    GROUP BY store_id
),
usage AS (
    SELECT store_id, count() AS conversations,
           1 - avgIf(resolved, intent = 'inventory_location') AS unfound_rate
    FROM store_ops.agent_conversations WHERE ts > now - INTERVAL 7 DAY AND ts <= now
    GROUP BY store_id
)
SELECT store_id, dictGet('store_ops.store_dict', 'name', store_id) AS store,
       u.conversations / dictGet('store_ops.store_dict', 'associates', store_id) / 7 AS convos_per_associate,
       p.pick_minutes AS pick_minutes, u.unfound_rate AS unfound_rate, p.orders AS orders,
       corr(convos_per_associate, pick_minutes) OVER () AS corr_pick,
       corr(convos_per_associate, unfound_rate) OVER () AS corr_unfound
FROM picks AS p INNER JOIN usage AS u USING (store_id)""", slow=True),

    # ---------------------------------------------------------------- store drilldown
    "store_sales": Tile(_sales_chart("sales_1m", "minute", "revenue", ONE_STORE)),
    "store_phantom": Tile(_phantom(ONE_STORE)),
    "store_orders": Tile(f"""
SELECT toString(order_id) AS order_id, order_channel, toUnixTimestamp(placed) AS placed_at,
       dateDiff('minute', placed, {NOW}) AS age_minutes, toUnixTimestamp(picked) > 0 AS is_picked
FROM ({_orders(8, ONE_STORE)})
WHERE {_IS_OPEN}
ORDER BY placed LIMIT 15"""),
    "store_conversations": Tile(f"""
SELECT toString(trace_id) AS trace_id, toUnixTimestamp(ts) AS t, agent_name, question_text,
       resolved, escalated, latency_ms
FROM store_ops.agent_conversations
WHERE store_id = {{store:UInt16}} AND ts > {NOW} - INTERVAL 2 HOUR AND ts <= {NOW}
ORDER BY ts DESC LIMIT 15"""),
}

SLOWEST_TRACES = """
SELECT toString(trace_id) AS trace_id, toUnixTimestamp(ts) AS t, store_id, agent_name, agent_version,
       duration_ms, status
FROM store_ops.agent_spans
WHERE span_kind = 'agent' AND ts >= toDateTime({at:UInt32}) AND ts < toDateTime({at:UInt32}) + INTERVAL 2 MINUTE
ORDER BY duration_ms DESC LIMIT 12"""

TRACE_SPANS = """
SELECT span_id, parent_span_id, toUnixTimestamp64Milli(ts) AS start_ms, span_kind, agent_name, agent_version,
       model, tool_name, duration_ms, input_tokens, output_tokens, cached_tokens, cost_usd, status,
       error_type, store_id, attributes
FROM store_ops.agent_spans
WHERE trace_id = {trace_id:UInt64}
  AND ts BETWEEN toDateTime({at:UInt32}) - INTERVAL 1 MINUTE AND toDateTime({at:UInt32}) + INTERVAL 10 MINUTE
ORDER BY span_id"""

TRACE_CONVERSATION = """
SELECT question_text, intent, resolved, escalated, abandoned
FROM store_ops.agent_conversations
WHERE trace_id = {trace_id:UInt64}
  AND ts BETWEEN toDateTime({at:UInt32}) - INTERVAL 1 MINUTE AND toDateTime({at:UInt32}) + INTERVAL 1 MINUTE
LIMIT 1"""
