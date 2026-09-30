"""Turn API usage into dollar figures and roll them up per round / agent / phase."""

from __future__ import annotations

import re

from .config import PRICING, ModelPrice
from .schemas import CallUsage, CostAgent, CostEntry, CostPhase, CostSummary, RoundCost

_PER_TOKEN = 1 / 1_000_000


def canonical_model(model: str) -> str:
    """Map Bedrock IDs (e.g. us.anthropic.claude-haiku-4-5-20251001-v1:0) to the pricing-table name."""
    name = re.sub(r"^(?:[a-z]+\.)?anthropic\.", "", model)
    name = re.sub(r"-v\d+(?::\d+)?$", "", name)
    return re.sub(r"-\d{8}$", "", name)


def price_for(model: str, requested_model: str | None = None) -> ModelPrice:
    for candidate in (model, requested_model):
        if candidate and canonical_model(candidate) in PRICING:
            return PRICING[canonical_model(candidate)]
    raise KeyError(f"No pricing configured for model {model!r}")


def cost_entry(
    usage: CallUsage,
    *,
    phase: CostPhase,
    agent: CostAgent,
    round: int | None = None,
    requested_model: str | None = None,
) -> CostEntry:
    price = price_for(usage.model, requested_model)
    usd = (
        usage.input_tokens * price.input
        + usage.cache_write_tokens * price.cache_write
        + usage.cache_read_tokens * price.cache_read
        + usage.output_tokens * price.output
    ) * _PER_TOKEN
    all_input = usage.input_tokens + usage.cache_write_tokens + usage.cache_read_tokens
    uncached_usd = (all_input * price.input + usage.output_tokens * price.output) * _PER_TOKEN
    return CostEntry(
        phase=phase,
        agent=agent,
        round=round,
        model=usage.model,
        input_tokens=usage.input_tokens,
        cache_write_tokens=usage.cache_write_tokens,
        cache_read_tokens=usage.cache_read_tokens,
        output_tokens=usage.output_tokens,
        usd=usd,
        uncached_usd=uncached_usd,
    )


def summarize(entries: list[CostEntry]) -> CostSummary:
    summary = CostSummary()
    rounds: dict[int, dict[str, float]] = {}
    for e in entries:
        summary.total_usd += e.usd
        summary.by_agent[e.agent] += e.usd
        summary.by_phase[e.phase] += e.usd
        summary.cache_savings_usd += e.uncached_usd - e.usd
        if e.phase == "turn" and e.round is not None:
            bucket = rounds.setdefault(e.round, {"a": 0.0, "b": 0.0})
            bucket[e.agent] += e.usd

    cumulative = 0.0
    for r in sorted(rounds):
        a, b = rounds[r]["a"], rounds[r]["b"]
        cumulative += a + b
        summary.by_round.append(RoundCost(round=r, a_usd=a, b_usd=b, total_usd=a + b, cumulative_usd=cumulative))
    return summary
