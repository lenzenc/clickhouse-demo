import numpy as np

from .. import ch
from ..chaos import Effect
from ..model import World
from . import agents, fulfillment, inventory, sales


def write_slice(world: World, rng: np.random.Generator, start: float, end: float,
                effects: list[Effect]) -> int:
    """Generate and insert everything that happens in [start, end). Returns rows inserted."""
    active = [e for e in effects if e.start < end and e.end > start]
    pos = sales.generate(world, rng, start, end, active)
    rows = ch.insert_arrow("pos_sales", pos) + pos.num_rows  # + sale rows added by the MV
    if (truck := inventory.deliveries(world, rng, start, end)) is not None:
        rows += ch.insert_arrow("inventory_events", truck)
    rows += ch.insert_arrow("fulfillment_events", fulfillment.generate(world, rng, start, end, active))
    spans, conversations = agents.generate(world, rng, start, end, active)
    rows += ch.insert_arrow("agent_spans", spans)
    rows += ch.insert_arrow("agent_conversations", conversations)
    return rows
