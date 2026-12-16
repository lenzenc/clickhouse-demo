"""Backfill the past week (plus one day, so 'vs last week' always has a baseline)."""
import multiprocessing as mp
import random
from datetime import datetime, timezone

import numpy as np

from . import ch, chaos, schema
from .generators import inventory, write_slice
from .model import World

SEED_DAYS = 8
CHUNK = 6 * 3600


def default_end() -> float:
    """Today at 17:00 UTC (noon Eastern), so a demo starts in the busy part of the day."""
    today = datetime.now().date()  # local calendar date
    return datetime(today.year, today.month, today.day, 17, tzinfo=timezone.utc).timestamp()


def scripted_effects(world: World, end: float) -> list[chaos.Effect]:
    rng = random.Random(7)
    hour, day = 3600, 86400
    plan = [("break_tool", end - 3 * day, 2 * hour), ("slow_model", end - 2 * day + 2 * hour, hour),
            ("runaway", end - day, 2 * hour), ("promo", end - 6 * hour, 24 * hour),
            ("freeze_sku", end - 5 * hour, 17 * hour), ("freeze_sku", end - 4 * hour, 16 * hour),
            ("freeze_sku", end - 3 * hour, 15 * hour), ("understaffed", end - 3 * hour, 6 * hour)]
    effects: list[chaos.Effect] = []
    for kind, start, duration in plan:
        effects.append(chaos.make_effect(world, kind, start, duration, source="scripted",
                                         taken=tuple(e.sku for e in effects), rng=rng))
    return effects


def _chunk(args) -> int:
    index, start, end, effects = args
    return write_slice(World(), np.random.default_rng(1000 + index), start, end, effects)


def run(end: float | None = None, workers: int = 4, log=print) -> None:
    end = end or default_end()
    start = end - SEED_DAYS * 86400
    world = World()
    ch.insert_arrow("stores", world.stores_table())
    ch.insert_arrow("products", world.products_table())
    schema.reload_dictionaries()

    effects = scripted_effects(world, end)
    log("Writing opening inventory counts...")
    total = ch.insert_arrow("inventory_events",
                            inventory.opening_counts(world, np.random.default_rng(1), start))
    tasks = [(i, t, min(t + CHUNK, end), effects)
             for i, t in enumerate(np.arange(start, end, CHUNK).tolist())]
    with mp.get_context("spawn").Pool(workers) as pool:
        for done, rows in enumerate(pool.imap_unordered(_chunk, tasks), 1):
            total += rows
            log(f"  chunk {done}/{len(tasks)}: {total:,} rows")

    chaos.save(effects)
    ch.client().insert("store_ops.sim_state", [[1, end, start, 1]],
                       column_names=["id", "sim_ts", "seed_start", "version"])
    log(f"Seeded {total:,} rows.")
