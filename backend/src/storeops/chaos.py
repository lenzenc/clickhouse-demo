"""Anomalies. The same Effect objects drive the scripted seed week and the live chaos panel."""
import random
import time
from dataclasses import dataclass

import numpy as np

from . import ch
from .model import World

KINDS = {
    "break_tool": "inventory_lookup is failing ~60% of calls",
    "slow_model": "claude-sonnet-5-5 latency is 4x",
    "freeze_sku": "Shelf is empty but the system still shows stock",
    "understaffed": "Order surge with too few pickers",
    "promo": "Chain-wide 20% off promo",
    "runaway": "Agents looping on the same tool",
}


@dataclass
class Effect:
    id: int
    kind: str
    start: float
    end: float
    description: str
    store_id: int = 0
    sku: int = 0
    source: str = "manual"
    version: int = 0

    def mask(self, ts: np.ndarray) -> np.ndarray:
        return (ts >= self.start) & (ts < self.end)


def make_effect(world: World, kind: str, start: float, duration: float, source="manual",
                taken: tuple = (), rng: random.Random | None = None) -> Effect:
    rng = rng or random.Random()
    effect = Effect(id=rng.getrandbits(62), kind=kind, start=start, end=start + duration,
                    description=KINDS[kind], source=source, version=int(time.time() * 1000))
    big_stores = np.argsort(-world.size)[:15]
    if kind == "freeze_sku":
        sku_idx = rng.choice([int(s) for s in world.popular[:8] if int(s) + 1 not in taken])
        store = int(rng.choice(big_stores))
        effect.store_id, effect.sku = store + 1, sku_idx + 1
        effect.description = f"{world.sku_names[sku_idx]} stopped selling at store #{store + 1:03d}"
    elif kind == "understaffed":
        store = int(rng.choice(big_stores))
        effect.store_id = store + 1
        effect.description = f"Order surge, short on pickers at store #{store + 1:03d}"
    elif kind == "promo":
        sku_idx = int(rng.choice(world.popular[3:30]))
        effect.sku = sku_idx + 1
        effect.description = f"20% off {world.sku_names[sku_idx]}, chain wide"
    return effect


_COLUMNS = "id, kind, source, store_id, sku, start_ts, end_ts, description, version"


def save(effects: list[Effect]) -> None:
    if effects:
        ch.client().insert(
            "store_ops.chaos_log",
            [[e.id, e.kind, e.source, e.store_id, e.sku, int(e.start), int(e.end), e.description, e.version]
             for e in effects],
            column_names=[c.strip() for c in _COLUMNS.split(",")],
        )


def load() -> list[Effect]:
    rows, _, _ = ch.query(
        "SELECT id, kind, source, store_id, sku, toUnixTimestamp(start_ts) AS start, "
        "toUnixTimestamp(end_ts) AS end, description, version FROM store_ops.chaos_log FINAL")
    return [Effect(**row) for row in rows]
