import numpy as np
import pyarrow as pa

from ..chaos import Effect
from ..model import World
from .common import seconds, take


def generate(world: World, rng, start: float, end: float, effects: list[Effect]) -> pa.Table:
    basket_ts, basket_store = world.arrivals(rng, start, end, world.daily_baskets)
    lines = 1 + rng.poisson(2.0, basket_ts.size)
    ts = np.repeat(basket_ts, lines)
    store = np.repeat(basket_store, lines)
    txn = np.repeat(rng.integers(1, 2**62, basket_ts.size), lines)
    channel = np.repeat(rng.choice(3, basket_ts.size, p=[.84, .09, .07]), lines)
    sku = np.searchsorted(world.sku_cum, rng.random(ts.size))
    promo = np.zeros(ts.size, dtype=np.uint32)
    price_factor = np.ones(ts.size, dtype=np.float32)

    for e in (e for e in effects if e.kind == "promo"):
        window = np.flatnonzero(e.mask(ts))
        if not window.size:
            continue
        # Lift: clone random basket lines and turn them into the promoted SKU (4x velocity).
        extra = rng.choice(window, rng.poisson(window.size * world.sku_p[e.sku - 1] * 3))
        ts, store, txn, channel = (np.concatenate([a, a[extra]]) for a in (ts, store, txn, channel))
        sku = np.concatenate([sku, np.full(extra.size, e.sku - 1)])
        promo = np.concatenate([promo, promo[extra]])
        price_factor = np.concatenate([price_factor, price_factor[extra]])
        on_promo = e.mask(ts) & (sku == e.sku - 1)
        promo[on_promo] = e.id % 4_000_000_000
        price_factor[on_promo] = 0.8

    keep = np.ones(ts.size, dtype=bool)
    for e in (e for e in effects if e.kind == "freeze_sku"):
        keep &= ~(e.mask(ts) & (store == e.store_id - 1) & (sku == e.sku - 1))

    ts, store, txn, channel, sku, promo, price_factor = (
        a[keep] for a in (ts, store, txn, channel, sku, promo, price_factor))
    return pa.table({
        "ts": seconds(ts),
        "store_id": world.store_ids[store],
        "txn_id": txn.astype(np.uint64),
        "sku": (sku + 1).astype(np.uint32),
        "dept": take(world.dept_names, world.sku_dept_code[sku]),
        "qty": rng.choice(np.array([1, 2, 3], dtype=np.uint8), ts.size, p=[.8, .15, .05]),
        "unit_price": world.sku_price[sku] * price_factor,
        "promo_id": promo,
        "channel": take(["store", "drive_up", "pickup"], channel),
    })
