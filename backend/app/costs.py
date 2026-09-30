"""Turn API usage into dollar figures and roll them up per round / agent / phase."""

from __future__ import annotations

from .config import PRICING, ModelPrice
from .schemas import CallUsage, CostAgent, CostEntry, CostPhase, CostSummary, RoundCost

_PER_TOKEN = 1 / 1_000_000


def price_for(model: str, requested_model: str | None = None) -> ModelPrice:
    if model in PRICING:
        return PRICING[model]
    if requested_model and requested_model in PRICING:
        return PRICING[requested_model]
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
