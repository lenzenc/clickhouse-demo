"""Agent conversations and their spans (root agent span, LLM calls, tool calls)."""
from functools import lru_cache

import numpy as np
import pyarrow as pa

from ..chaos import Effect
from ..model import (AGENTS, INTENTS, MODEL_LATENCY_MS, MODEL_PRICES, MODELS, TOOL_LATENCY_MS,
                     TOOLS, World)
from .common import seconds, take

TEMPLATES = [t for intent in INTENTS for t in intent[4]]
TEMPLATE_OFFSET = np.cumsum([0] + [len(i[4]) for i in INTENTS])[:-1]
TEMPLATE_COUNT = np.array([len(i[4]) for i in INTENTS])


@lru_cache(maxsize=1)
def _questions(names: tuple) -> pa.Array:
    return pa.array([t.format(p=name) for t in TEMPLATES for name in names], pa.string())


def generate(world: World, rng, start: float, end: float, effects: list[Effect]) -> tuple[pa.Table, pa.Table]:
    ts, store = world.arrivals(rng, start, end, world.daily_conversations)
    n = ts.size
    shares = np.array([i[2] for i in INTENTS])
    intent = rng.choice(len(INTENTS), n, p=shares / shares.sum())
    sku = np.searchsorted(world.sku_cum, rng.random(n))
    stuck = np.zeros(n, dtype=bool)  # questions about a frozen SKU

    for e in (e for e in effects if e.kind == "freeze_sku"):
        overlap = max(0.0, min(end, e.end) - max(start, e.start))
        extra = rng.poisson(overlap / 150)
        if extra:
            ts = np.concatenate([ts, max(start, e.start) + rng.random(extra) * overlap])
            store = np.concatenate([store, np.full(extra, e.store_id - 1)])
            intent = np.concatenate([intent, np.zeros(extra, dtype=int)])
            sku = np.concatenate([sku, np.full(extra, e.sku - 1)])
            stuck = np.concatenate([stuck, np.ones(extra, dtype=bool)])
    n = ts.size

    agent = np.array([i[1] for i in INTENTS])[intent]
    model = np.array([a[1] for a in AGENTS])[agent]
    candidate = rng.random(n) < 0.35  # share of traffic on the newer agent version
    adoption = world.adoption[store]

    # Number of tool calls per trace, with rare runaway loops.
    tools_used = np.clip(1 + rng.poisson(1.0, n), 1, 6)
    runaway_p = np.full(n, 0.0002)
    for e in (e for e in effects if e.kind == "runaway"):
        runaway_p[e.mask(ts)] = 0.03
    runaway = rng.random(n) < runaway_p
    tools_used[runaway] = rng.integers(12, 28, runaway.sum())

    # Lay out spans: position 0 is the root, then llm, tool, llm, ..., llm.
    per_trace = 2 * tools_used + 2
    first = np.cumsum(per_trace) - per_trace
    trace = np.repeat(np.arange(n), per_trace)
    total = trace.size
    pos = np.arange(total) - first[trace]
    root = pos == 0
    llm = pos % 2 == 1
    tool = ~root & ~llm
    span_ts = ts[trace]

    agent_tools = np.array([a[2] for a in AGENTS])
    pick = rng.integers(0, 2, total)
    pick[runaway[trace]] = 0
    tool_idx = np.where(tool, agent_tools[agent[trace], pick], -1)

    duration = np.zeros(total)
    span_model = model[trace]
    duration[llm] = MODEL_LATENCY_MS[span_model[llm]] * rng.lognormal(0, 0.4, llm.sum())
    duration[tool] = TOOL_LATENCY_MS[tool_idx[tool]] * rng.lognormal(0, 0.5, tool.sum())
    for e in (e for e in effects if e.kind == "slow_model"):
        duration[e.mask(span_ts) & llm & (span_model == 1)] *= 4

    error_p = np.where(tool, 0.008, 0.0015)
    error_p[root] = 0
    error_p[tool & (tool_idx == 0) & candidate[trace]] = 0.02
    broken = np.zeros(total, dtype=bool)
    for e in (e for e in effects if e.kind == "break_tool"):
        broken |= e.mask(span_ts) & (tool_idx == 0)
    error_p[broken] = 0.6
    error = rng.random(total) < error_p
    duration[broken & error] = 3000 * rng.lognormal(0, 0.15, (broken & error).sum())  # timeouts
    error_code = np.zeros(total, dtype=int)
    error_code[error & tool] = 1
    error_code[error & llm] = 2
    error_code[error & broken] = 3

    step = np.maximum(pos - 1, 0) // 2
    input_tokens = np.where(llm, 1100 + 650 * step + rng.integers(0, 500, total), 0)
    cached = (input_tokens * rng.uniform(0.35, 0.85, total)).astype(np.int64)
    output_tokens = np.where(llm, rng.lognormal(np.log(170), 0.5, total), 0).astype(np.int64)
    price_in, price_out = MODEL_PRICES[span_model, 0], MODEL_PRICES[span_model, 1]
    cost = ((input_tokens - cached) * price_in + cached * price_in * 0.1 + output_tokens * price_out) / 1e6

    # Children run back to back; the root spans them all.
    child = np.where(root, 0, duration)
    elapsed = np.cumsum(child)
    offset = elapsed - child - elapsed[first][trace]
    trace_latency = np.bincount(trace, weights=child, minlength=n) + 40
    duration[root] = trace_latency
    span_ms = (span_ts * 1000 + offset).astype(np.int64)

    # Outcomes.
    tool_failed = np.bincount(trace, weights=(error & tool & broken), minlength=n) > 0
    base = np.array([i[3] for i in INTENTS])[intent]
    base = np.where(intent == 0, base + 0.2 * adoption + world.find_noise[store], base)
    base[tool_failed] = 0.2
    base[runaway] = 0.25
    base[stuck] = 0.15
    resolved = rng.random(n) < base
    escalated = ~resolved & (rng.random(n) < np.where(tool_failed, 0.85, 0.5))
    abandoned = ~resolved & ~escalated & (rng.random(n) < 0.6)

    trace_id = rng.integers(1, 2**62, n).astype(np.uint64)
    associate = world.store_ids[store].astype(np.uint32) * 1000 + rng.integers(0, world.associates[store])
    store_id = world.store_ids[store]
    template = TEMPLATE_OFFSET[intent] + rng.integers(0, TEMPLATE_COUNT[intent])

    names = [a[0] for a in AGENTS]
    versions = [v for a in AGENTS for v in a[3]]
    version_code = agent * 2 + candidate
    kind_code = np.where(root, 0, np.where(llm, 1, 2))
    root_error = root & tool_failed[trace]

    spans = pa.table({
        "ts": pa.array(span_ms, pa.timestamp("ms")),
        "trace_id": trace_id[trace],
        "span_id": (pos + 1).astype(np.uint16),
        "parent_span_id": np.where(root, 0, 1).astype(np.uint16),
        "store_id": store_id[trace],
        "associate_id": associate[trace].astype(np.uint32),
        "agent_name": take(names, agent[trace]),
        "agent_version": take(versions, version_code[trace]),
        "span_kind": take(["agent", "llm", "tool"], kind_code),
        "model": take(MODELS + [""], np.where(tool, 3, span_model)),
        "tool_name": take(TOOLS + [""], np.where(tool, tool_idx, len(TOOLS))),
        "duration_ms": duration.astype(np.uint32),
        "input_tokens": input_tokens.astype(np.uint32),
        "output_tokens": output_tokens.astype(np.uint32),
        "cached_tokens": cached.astype(np.uint32),
        "cost_usd": cost,
        "status": take(["ok", "error"], (error | root_error).astype(int)),
        "error_type": take(["", "tool_error", "model_overloaded", "tool_timeout"], error_code),
        "retrieval_score": np.where(tool & (tool_idx == 2), rng.beta(6, 2.5, total), 0).astype(np.float32),
    })
    conversations = pa.table({
        "ts": seconds(ts),
        "trace_id": trace_id,
        "store_id": store_id,
        "associate_id": associate.astype(np.uint32),
        "agent_name": take(names, agent),
        "agent_version": take(versions, version_code),
        "intent": take([i[0] for i in INTENTS], intent),
        "question_template": take(TEMPLATES, template),
        "question_text": take(_questions(tuple(world.sku_names)), template * world.n_skus + sku),
        "sku": (sku + 1).astype(np.uint32),
        "resolved": resolved.astype(np.uint8),
        "escalated": escalated.astype(np.uint8),
        "abandoned": abandoned.astype(np.uint8),
        "steps": np.minimum(tools_used, 255).astype(np.uint8),
        "cost_usd": np.bincount(trace, weights=cost, minlength=n),
        "latency_ms": trace_latency.astype(np.uint32),
    })
    return spans, conversations
