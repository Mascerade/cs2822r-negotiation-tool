from __future__ import annotations

import pytest

from app.costs import cost_entry, summarize
from app.schemas import CallUsage


def test_haiku_cost_with_cache():
    usage = CallUsage(
        model="claude-haiku-4-5", input_tokens=1_000, cache_write_tokens=0, cache_read_tokens=10_000, output_tokens=200
    )
    entry = cost_entry(usage, phase="turn", agent="a", round=1)
    # 1000 * $1 + 10000 * $0.10 + 200 * $5, per million
    assert entry.usd == pytest.approx((1_000 + 1_000 + 1_000) / 1_000_000)
    assert entry.uncached_usd == pytest.approx((11_000 * 1 + 200 * 5) / 1_000_000)


def test_sonnet_cost():
    usage = CallUsage(model="claude-sonnet-5-5", input_tokens=40_000, output_tokens=8_000)
    entry = cost_entry(usage, phase="observer", agent="observer")
    assert entry.usd == pytest.approx((40_000 * 2 + 8_000 * 10) / 1_000_000)


def test_cache_write_is_premium():
    usage = CallUsage(model="claude-haiku-4-5", cache_write_tokens=10_000)
    entry = cost_entry(usage, phase="turn", agent="a", round=1)
    assert entry.usd == pytest.approx(10_000 * 1.25 / 1_000_000)
    assert entry.uncached_usd - entry.usd < 0  # writing the cache costs extra up front


def test_unknown_fallback_model_uses_requested_price():
    usage = CallUsage(model="claude-mystery-9", input_tokens=1_000_000)
    entry = cost_entry(usage, phase="observer", agent="observer", requested_model="claude-sonnet-5-5")
    assert entry.usd == pytest.approx(2.0)


def test_summary_rollups():
    entries = [
        cost_entry(CallUsage(model="claude-haiku-4-5", input_tokens=1_000_000), phase="turn", agent="a", round=1),
        cost_entry(CallUsage(model="claude-haiku-4-5", input_tokens=2_000_000), phase="turn", agent="b", round=1),
        cost_entry(CallUsage(model="claude-haiku-4-5", output_tokens=200_000), phase="turn", agent="a", round=2),
        cost_entry(CallUsage(model="claude-haiku-4-5", input_tokens=500_000), phase="debrief", agent="b"),
        cost_entry(CallUsage(model="claude-sonnet-5-5", input_tokens=1_000_000), phase="observer", agent="observer"),
    ]
    s = summarize(entries)
    assert s.total_usd == pytest.approx(1 + 2 + 1 + 0.5 + 2)
    assert s.by_agent == pytest.approx({"a": 2.0, "b": 2.5, "observer": 2.0})
    assert s.by_phase == pytest.approx({"turn": 4.0, "debrief": 0.5, "observer": 2.0})
    assert [(r.round, r.a_usd, r.b_usd, r.cumulative_usd) for r in s.by_round] == [(1, 1.0, 2.0, 3.0), (2, 1.0, 0.0, 4.0)]
    assert s.total_usd == pytest.approx(sum(e.usd for e in entries))


@pytest.mark.parametrize(
    "bedrock_id, expected",
    [
        ("us.anthropic.claude-haiku-4-5-20251001-v1:0", "claude-haiku-4-5"),
        ("global.anthropic.claude-sonnet-5-5", "claude-sonnet-5-5"),
        ("us.anthropic.claude-opus-4-6-v1", "claude-opus-4-6"),
        ("claude-haiku-4-5", "claude-haiku-4-5"),
    ],
)
def test_canonical_model_strips_bedrock_prefixes(bedrock_id, expected):
    from app.costs import canonical_model

    assert canonical_model(bedrock_id) == expected


def test_bedrock_ids_are_priced():
    usage = CallUsage(model="us.anthropic.claude-haiku-4-5-20251001-v1:0", input_tokens=1_000_000)
    assert cost_entry(usage, phase="turn", agent="a", round=1).usd == pytest.approx(1.0)
