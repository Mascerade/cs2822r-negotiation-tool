"""Runtime configuration: model IDs, pricing, paths, and API key loading."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
KEY_FILE = Path(os.environ.get("NEGOTIAITOR_KEY_FILE", REPO_ROOT / "api-key.json"))
DATA_DIR = Path(os.environ.get("NEGOTIAITOR_DATA_DIR", REPO_ROOT / "backend" / "data"))

# "harvard": HUIT AI Services Bedrock gateway (Harvard API Portal key, sent as x-api-key).
# "anthropic": the Claude API directly (Anthropic Console key).
PROVIDER = os.environ.get("NEGOTIAITOR_PROVIDER", "harvard")
HARVARD_BASE_URL = os.environ.get("NEGOTIAITOR_HARVARD_BASE_URL", "https://apis.huit.harvard.edu/ais-bedrock-llm/v2")

_DEFAULT_MODELS = {
    # On the gateway, Sonnet 5.5 is refused (403) and Sonnet 5 rejects structured outputs
    # (output_config.format and strict tools), which the observer's report relies on.
    # Sonnet 4.6 supports them. The us. prefix keeps processing in the US.
    "harvard": ("us.anthropic.claude-haiku-4-5-20251001-v1:0", "us.anthropic.claude-sonnet-4-6"),
    # Haiku 5.5 simulates as well as Haiku 4.5 at a tenth of the price (docs/MODEL_STUDY.md).
    # The gateway keeps Haiku 4.5 until Haiku 5.5 is confirmed there.
    "anthropic": ("claude-haiku-5-5", "claude-sonnet-5-5"),
}
NEGOTIATOR_MODEL = os.environ.get("NEGOTIAITOR_NEGOTIATOR_MODEL", _DEFAULT_MODELS[PROVIDER][0])
OBSERVER_MODEL = os.environ.get("NEGOTIAITOR_OBSERVER_MODEL", _DEFAULT_MODELS[PROVIDER][1])

# Haiku 4.5 takes a fixed thinking budget. A small one fixes basic misjudgments (e.g. countering
# below an offer that already beats your goal) for a few tenths of a cent per turn.
# Newer models reject budgets and think adaptively instead, steered by effort.
NEGOTIATOR_THINKING_BUDGET = 1500
NEGOTIATOR_BUDGET_THINKING = "haiku-4-5" in NEGOTIATOR_MODEL
NEGOTIATOR_EFFORT = os.environ.get("NEGOTIAITOR_NEGOTIATOR_EFFORT", "low")
NEGOTIATOR_MAX_TOKENS = 1500 + NEGOTIATOR_THINKING_BUDGET if NEGOTIATOR_BUDGET_THINKING else 8000
DEBRIEF_MAX_TOKENS = 4000
OBSERVER_MAX_TOKENS = 32000
OBSERVER_EFFORT = "high"
OBSERVER_BETAS = ["server-side-fallback-2026-07-01"]

MAX_UPLOAD_BYTES = 20 * 1024 * 1024

# v2 case pipeline. Every case-level call (analysis, design, synthesis, quiz, graph,
# strategy matching and prediction) uses the observer model through LLM.structured().
CASE_MAX_TOKENS = int(os.environ.get("NEGOTIAITOR_CASE_MAX_TOKENS", "24000"))
# One level below what we started with: the model study found no loss in lessons, quiz or map.
CASE_EFFORT_HIGH = os.environ.get("NEGOTIAITOR_CASE_EFFORT_HIGH", "medium")  # analysis and synthesis, which the user leans on most
CASE_EFFORT_MEDIUM = os.environ.get("NEGOTIAITOR_CASE_EFFORT_MEDIUM", "low")  # everything else
# Simulations running at once. The Harvard gateway rate-limits, so keep this modest.
SIM_CONCURRENCY = int(os.environ.get("NEGOTIAITOR_SIM_CONCURRENCY", "4"))
# Strategy tests: an early read after this many simulations, then continue to the max.
STRATEGY_EARLY_SIMS = 3
STRATEGY_MAX_SIMS = 6


@dataclass(frozen=True)
class ModelPrice:
    """USD per million tokens. Cache writes assume the default 5-minute TTL."""

    input: float
    output: float
    cache_write: float
    cache_read: float


PRICING: dict[str, ModelPrice] = {
    "claude-haiku-4-5": ModelPrice(input=1.00, output=5.00, cache_write=1.25, cache_read=0.10),
    # Rates for prompts up to 100K tokens; longer prompts cost 5x, which our turns never reach.
    "claude-haiku-5-5": ModelPrice(input=0.10, output=0.50, cache_write=0.125, cache_read=0.01),
    "claude-sonnet-5-5": ModelPrice(input=2.00, output=10.00, cache_write=2.50, cache_read=0.20),
    # Models the observer's server-side refusal fallback may route to.
    "claude-sonnet-5": ModelPrice(input=2.00, output=10.00, cache_write=2.50, cache_read=0.20),
    "claude-sonnet-4-6": ModelPrice(input=3.00, output=15.00, cache_write=3.75, cache_read=0.30),
    "claude-opus-5-5": ModelPrice(input=4.00, output=20.00, cache_write=5.00, cache_read=0.40),
    "claude-opus-4-8": ModelPrice(input=5.00, output=25.00, cache_write=6.25, cache_read=0.50),
}


def load_api_key() -> str:
    """Read the Claude API key from the key file (`{"claude-key": "..."}`), else from ANTHROPIC_API_KEY."""
    try:
        data = json.loads(KEY_FILE.read_text())
    except FileNotFoundError as exc:
        env_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        if env_key:
            return env_key
        raise RuntimeError(f"No API key: create {KEY_FILE} or set ANTHROPIC_API_KEY") from exc
    key = str(data.get("claude-key") or "").strip()
    if not key:
        raise RuntimeError(f'API key file {KEY_FILE} has no "claude-key" entry')
    return key
