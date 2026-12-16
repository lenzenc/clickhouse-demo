import asyncio
import json
import logging
import math
import re
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from .. import ch
from ..chaos import KINDS
from ..live import LiveGenerator
from . import queries

log = logging.getLogger("storeops.api")
REFRESH_SECONDS = 2.0
SLOW_EVERY = 8
live: LiveGenerator


@asynccontextmanager
async def lifespan(app: FastAPI):
    global live
    live = LiveGenerator()
    live.start()
    log.info("live generator running; API ready")
    yield
    live.stop()


app = FastAPI(title="Store Companion, observed", lifespan=lifespan)


def _clean(value):
    """NaN/inf are not valid JSON."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    return value


def run_tile(name: str, store: int = 1, raw: bool = False) -> dict:
    tile = queries.TILES[name]
    sql = tile.raw if raw and tile.raw else tile.sql
    params = {"now": int(live.sim_now), "store": store}
    shown = re.sub(r"\{(\w+):\w+\}", lambda m: str(params.get(m[1], m[0])), sql).strip()
    try:
        rows, ms, read_rows = ch.query(sql, params)
    except Exception as error:  # surface query failures on the tile itself
        log.exception("tile %s failed", name)
        return {"name": name, "error": str(error)[:300], "rows": [], "ms": 0, "read_rows": 0, "sql": shown}
    return {"name": name, "rows": _clean(rows), "ms": round(ms, 1), "read_rows": read_rows,
            "sql": shown, "raw": bool(raw and tile.raw), "has_raw": bool(tile.raw)}


def meta() -> dict:
    total = ch.command("SELECT sum(rows) FROM system.parts WHERE database = 'store_ops' AND active AND table IN "
                       "('pos_sales', 'inventory_events', 'fulfillment_events', 'agent_spans', 'agent_conversations')")
    active = [{"kind": e.kind, "description": e.description, "end": e.end, "source": e.source}
              for e in list(live.effects) if e.start <= live.sim_now < e.end]
    return {"sim_now": live.sim_now, "total_rows": int(total), "rows_per_sec": round(live.rows_per_sec),
            "active": active}


@app.get("/api/stream")
async def stream(request: Request, tiles: str, store: int = 1, raw: str = ""):
    names = [n for n in tiles.split(",") if n in queries.TILES]
    raw_names = set(raw.split(","))

    async def events():
        tick = 0
        while not await request.is_disconnected():
            began = time.monotonic()
            yield {"event": "meta", "data": json.dumps(await asyncio.to_thread(meta))}
            due = [n for n in names if tick % SLOW_EVERY == 0 or not queries.TILES[n].slow]
            jobs = [asyncio.to_thread(run_tile, n, store, n in raw_names) for n in due]
            for job in asyncio.as_completed(jobs):
                yield {"event": "tile", "data": json.dumps(await job)}
            tick += 1
            await asyncio.sleep(max(0.2, REFRESH_SECONDS - (time.monotonic() - began)))

    return EventSourceResponse(events())


@app.get("/api/tiles/{name}")
def tile(name: str, store: int = 1, raw: bool = False):
    if name not in queries.TILES:
        raise HTTPException(404, "unknown tile")
    return run_tile(name, store, raw)


@app.get("/api/stores")
def stores():
    rows, _, _ = ch.query("SELECT store_id, name, region FROM store_ops.stores ORDER BY name")
    return rows


@app.get("/api/traces")
def traces(at: int):
    rows, ms, read_rows = ch.query(queries.SLOWEST_TRACES, {"at": at})
    return {"rows": rows, "ms": round(ms, 1), "read_rows": read_rows}


@app.get("/api/trace/{trace_id}")
def trace(trace_id: int, at: int):
    params = {"trace_id": trace_id, "at": at}
    spans, ms, read_rows = ch.query(queries.TRACE_SPANS, params)
    conversation, _, _ = ch.query(queries.TRACE_CONVERSATION, params)
    return {"spans": spans, "conversation": conversation[0] if conversation else None,
            "ms": round(ms, 1), "read_rows": read_rows}


class Injection(BaseModel):
    kind: str
    sim_hours: float = 3.0


@app.post("/api/chaos")
def inject(body: Injection):
    if body.kind not in KINDS or not 0 < body.sim_hours <= 24:
        raise HTTPException(400, "unknown kind or duration")
    effect = live.inject(body.kind, body.sim_hours)
    return {"description": effect.description, "store_id": effect.store_id, "sku": effect.sku}


@app.delete("/api/chaos")
def clear():
    return {"cleared": live.clear()}
