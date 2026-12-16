"""Pickup and drive-up orders. All stage events are written when the order is placed;
queries only look at events up to the simulated 'now'."""
import numpy as np
import pyarrow as pa

from ..chaos import Effect
from ..model import World
from .common import seconds, take

STAGES = ["placed", "picking", "picked", "staged", "handed_off"]


def generate(world: World, rng, start: float, end: float, effects: list[Effect]) -> pa.Table:
    ts, store = world.arrivals(rng, start, end, world.daily_orders)
    short_staffed = [e for e in effects if e.kind == "understaffed"]
    for e in short_staffed:
        # Surge: several extra orders for the affected store while the effect is active.
        overlap = max(0.0, min(end, e.end) - max(start, e.start))
        n = rng.poisson(world.daily_orders[e.store_id - 1] * 4 * overlap / 86400)
        if n:
            ts = np.concatenate([ts, max(start, e.start) + rng.random(n) * overlap])
            store = np.concatenate([store, np.full(n, e.store_id - 1)])

    n = ts.size
    speed = (1.45 - 0.75 * world.adoption[store]) * world.pick_noise[store]  # higher adoption, faster picking
    wait = rng.lognormal(np.log(10), 0.6, n) * speed
    for e in short_staffed:
        wait[e.mask(ts) & (store == e.store_id - 1)] *= 8
    pick = rng.lognormal(np.log(14), 0.45, n) * speed
    stage = rng.lognormal(np.log(5), 0.4, n)
    handoff = rng.lognormal(np.log(28), 0.8, n)
    minutes = np.stack([np.zeros(n), wait, pick, stage, handoff], axis=1)
    at = ts[:, None] + np.cumsum(minutes, axis=1) * 60

    order_id = rng.integers(1, 2**62, n)
    channel = rng.choice(2, n, p=[.45, .55])
    return pa.table({
        "ts": seconds(at.ravel()),
        "store_id": np.repeat(world.store_ids[store], 5),
        "order_id": np.repeat(order_id, 5).astype(np.uint64),
        "stage": take(STAGES, np.tile(np.arange(5), n)),
        "channel": take(["pickup", "drive_up"], np.repeat(channel, 5)),
    })
