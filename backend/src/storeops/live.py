"""Live generator: advances simulated time at 12x wall time and writes what happened."""
import logging
import threading
import time

import numpy as np

from . import ch, chaos
from .config import settings
from .generators import write_slice
from .model import World

log = logging.getLogger("storeops.live")
TICK = 1.0
MAX_LAG = 600  # simulated seconds; beyond this (laptop slept) pause the clock instead of bursting


class LiveGenerator:
    def __init__(self):
        self.world = World()
        rows, _, _ = ch.query("SELECT sim_ts, seed_start, version FROM store_ops.sim_state FINAL")
        if not rows:
            raise RuntimeError("Database is not seeded. Run: uv run storeops seed")
        self.sim_now: float = rows[0]["sim_ts"]
        self.seed_start: float = rows[0]["seed_start"]
        self._version = rows[0]["version"]
        self.effects = chaos.load()
        self.rows_per_sec = 0.0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=10)

    def _run(self):
        rng = np.random.default_rng()
        anchor_sim, anchor_wall = self.sim_now, time.time()
        while not self._stop.is_set():
            began = time.time()
            target = anchor_sim + (began - anchor_wall) * settings.time_compression
            if target - self.sim_now > MAX_LAG:
                target = self.sim_now + settings.time_compression
                anchor_sim, anchor_wall = target, began
            try:
                with self._lock:
                    effects = list(self.effects)
                rows = write_slice(self.world, rng, self.sim_now, target, effects)
                self._version += 1
                ch.client().insert("store_ops.sim_state", [[1, target, self.seed_start, self._version]],
                                   column_names=["id", "sim_ts", "seed_start", "version"])
                self.sim_now = target
                self.rows_per_sec = 0.8 * self.rows_per_sec + 0.2 * rows / TICK
            except Exception:
                log.exception("live tick failed; retrying")
            self._stop.wait(max(0.05, TICK - (time.time() - began)))

    # --- chaos ------------------------------------------------------------------
    def inject(self, kind: str, sim_hours: float) -> chaos.Effect:
        with self._lock:
            taken = tuple(e.sku for e in self.effects if e.end > self.sim_now)
            effect = chaos.make_effect(self.world, kind, self.sim_now, sim_hours * 3600, taken=taken)
            self.effects.append(effect)
        chaos.save([effect])
        return effect

    def clear(self) -> int:
        with self._lock:
            active = [e for e in self.effects if e.end > self.sim_now]
            for e in active:
                e.end = self.sim_now
                e.version = int(time.time() * 1000)
        chaos.save(active)
        return len(active)
