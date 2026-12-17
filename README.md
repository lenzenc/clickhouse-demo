# Store Companion, observed

A ClickHouse real-time analytics demo. AI associate-assistant agents work across a
200-store retail chain, and one dashboard joins **agent telemetry** (latency, cost,
errors, unanswered questions) to **store outcomes** (sales, phantom out-of-stocks,
pickup SLA misses). All data is synthetic.

![Dashboard tour and chaos demo](docs/media/dashboard-demo.gif)

*A 50-second tour of every tab, then a broken tool showing up in the error rate and a slow
trace. [Watch the full-quality video (MP4)](docs/media/dashboard-demo.mp4).*

## Run it

Needs Docker, [uv](https://docs.astral.sh/uv/) and Node.

```sh
make demo      # starts ClickHouse, installs, seeds, runs API and UI
```

Then open http://localhost:5173.

To start over from nothing, stop the app and run `make reset`. It deletes the ClickHouse
container **and its data volume**, then starts ClickHouse, seeds and runs the app.

Or step by step: `make up`, `make setup`, `make seed`, then `make serve` and `make ui`
in two terminals.

## Screenshots

**Fleet overview.** KPI tiles, sales against the same time last week, and a map of store health.

![Fleet overview](docs/images/fleet.png)

**Agents.** Latency percentiles, tool error rate, model cost, unanswered questions and runaway traces.

![Agents](docs/images/agents.png)

**Store ops.** Phantom out-of-stocks, pickup SLA, the pickup funnel and promo lift.

![Store ops](docs/images/store-ops.png)

**Adoption vs. outcomes.** One join across agent conversations and fulfilled orders, one dot per store.

![Adoption vs. outcomes](docs/images/adoption.png)

**Store drilldown.** Click a store on the map to see its sales, conversations, phantom stock and orders.

![Store drilldown](docs/images/store-drilldown.png)

**Chaos panel and trace waterfall.** Inject anomalies, then open a slow trace from the Agents tab.

![Chaos panel](docs/images/chaos-panel.png)

![Trace waterfall](docs/images/trace.png)

## Time

- The seed writes 8 days (a week, plus a day so "vs last week" always has a baseline),
  about 118M rows, in under a minute on a 10-core Mac.
- Live data runs at **12×**: 5 minutes on your clock is 1 hour in the stores.
- The simulated clock only advances while `make serve` runs, and resumes where it stopped.
- The seed ends at noon Eastern. `make reset` returns there, which is useful before a
  demo: a long session eventually reaches night-time, when the stores are quiet.
- Disk grows while live data flows (roughly 10M rows an hour). `make reset` clears it.

## A 10-minute demo script (50 minutes to 2 hours of store time)

1. **Fleet overview.** Point at the row count and each tile's query time.
2. **Chaos → Break inventory_lookup.** Open *Agents*: the tool error rate jumps within
   seconds. Click the latency chart, open a slow trace, and see the timeout.
3. **Chaos → Freeze a SKU.** Open *Store ops*; the item appears under phantom
   out-of-stocks within a few minutes. Meanwhile, "Where is the …?" questions for it
   go unanswered on *Agents*.
4. **Chaos → Order surge, short staffed.** The open-order backlog grows at once; SLA
   breaches follow after about 75 simulated minutes (6 real ones).
5. **Adoption vs. outcomes.** One join across the two event streams.

The seeded week already contains a live promo, three frozen SKUs and a short-staffed
store, so no tile starts empty.

## What it shows off in ClickHouse

| Feature | Where |
|---|---|
| Materialized views into `AggregatingMergeTree` rollups | `sales_1m`, `agent_1m`, `sku_daily` |
| Cascading materialized views | `pos_sales` → `inventory_events` → `on_hand` |
| `quantilesTDigest` states merged at query time | latency percentiles |
| `ASOF JOIN` | phantom out-of-stock: store traffic since an item's last sale |
| `windowFunnel` | pickup and drive-up funnel |
| Dictionaries | store and product names |
| `LowCardinality`, `Map`, bloom-filter skip index | `agent_spans` and trace lookup |

Every tile has a **SQL** button, and the sales and latency charts can switch between
the rollup and the raw table to compare rows read.

## Layout

```
clickhouse/     schema and server config
backend/        uv project: generators, seeder, live stream, FastAPI (SSE)
  src/storeops/api/queries.py   every dashboard query
frontend/       React + ECharts dashboard
```

Settings are in `.env` (see `.env.example`). `SCALE` multiplies data volume; reseed
after changing it. The credentials in `docker-compose.yml` are for local use only, and
ClickHouse and the API listen on localhost.

Model names and token prices in the data are illustrative.
