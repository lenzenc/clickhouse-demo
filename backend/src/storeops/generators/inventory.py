"""Stock arriving at stores. Sales decrements come from a materialized view on pos_sales."""
import numpy as np
import pyarrow as pa

from ..model import LINES_PER_DAY, N_STORES, World
from .common import seconds, take

UNITS_PER_LINE = 1.25


def _daily_units(world: World, store: int) -> np.ndarray:
    return LINES_PER_DAY * world.scale * UNITS_PER_LINE * world.size[store] / N_STORES * world.sku_p


def _table(world: World, ts, store, sku, delta, event_type: str) -> pa.Table:
    return pa.table({
        "ts": seconds(ts),
        "store_id": world.store_ids[store],
        "sku": (sku + 1).astype(np.uint32),
        "event_type": take([event_type], np.zeros(ts.size, dtype=np.int64)),
        "delta": delta.astype(np.int32),
    })


def _per_store(world: World, rng, stores_and_times, quantity, event_type) -> pa.Table | None:
    parts = []
    skus = np.arange(world.n_skus)
    for store, at in stores_and_times:
        parts.append(_table(world, np.full(world.n_skus, at), np.full(world.n_skus, store), skus,
                            quantity(store), event_type))
    return pa.concat_tables(parts) if parts else None


def opening_counts(world: World, rng, at: float) -> pa.Table:
    return _per_store(world, rng, ((s, at) for s in range(N_STORES)),
                      lambda s: np.ceil(_daily_units(world, s) * 2) + 12, "count")


def deliveries(world: World, rng, start: float, end: float) -> pa.Table | None:
    """Each store gets one truck a day, between 4 and 5 AM local time."""
    due = []
    for store in range(N_STORES):
        offset = 4 * 3600 - world.tz[store] * 3600 + (store * 997) % 3600
        first = np.ceil((start - offset) / 86400)
        at = first * 86400 + offset
        while at < end:
            due.append((store, at))
            at += 86400
    return _per_store(world, rng, due, lambda s: rng.poisson(_daily_units(world, s) * 1.08), "receipt")
