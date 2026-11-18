from __future__ import annotations

from app import config
from app.llm import negotiator_thinking


def test_haiku_4_5_keeps_its_fixed_budget(monkeypatch):
    monkeypatch.setattr(config, "NEGOTIATOR_BUDGET_THINKING", True)
    params = negotiator_thinking()
    assert params == {"thinking": {"type": "enabled", "budget_tokens": config.NEGOTIATOR_THINKING_BUDGET}}


def test_newer_models_think_adaptively_at_the_configured_effort(monkeypatch):
    monkeypatch.setattr(config, "NEGOTIATOR_BUDGET_THINKING", False)
    monkeypatch.setattr(config, "NEGOTIATOR_EFFORT", "medium")
    params = negotiator_thinking()
    assert params == {"thinking": {"type": "adaptive"}, "output_config": {"effort": "medium"}}
    assert "budget_tokens" not in params["thinking"]


def test_haiku_5_5_is_priced():
    from app.costs import price_for

    assert price_for("claude-haiku-5-5").input == 0.10
