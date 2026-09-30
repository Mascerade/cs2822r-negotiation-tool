"""Runtime configuration: model IDs, pricing, paths, and API key loading."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
KEY_FILE = Path(os.environ.get("NEGOTIAITOR_KEY_FILE", REPO_ROOT / "api-key.json"))
DATA_DIR = Path(os.environ.get("NEGOTIAITOR_DATA_DIR", REPO_ROOT / "backend" / "data"))

NEGOTIATOR_MODEL = "claude-haiku-4-5"
OBSERVER_MODEL = "claude-sonnet-5-5"

NEGOTIATOR_MAX_TOKENS = 1500
DEBRIEF_MAX_TOKENS = 4000
OBSERVER_MAX_TOKENS = 32000
OBSERVER_EFFORT = "high"
OBSERVER_BETAS = ["server-side-fallback-2026-07-01"]

MAX_UPLOAD_BYTES = 20 * 1024 * 1024


@dataclass(frozen=True)
class ModelPrice:
    """USD per million tokens. Cache writes assume the default 5-minute TTL."""

    input: float
    output: float
    cache_write: float
    cache_read: float


PRICING: dict[str, ModelPrice] = {
    "claude-haiku-4-5": ModelPrice(input=1.00, output=5.00, cache_write=1.25, cache_read=0.10),
    "claude-sonnet-5-5": ModelPrice(input=2.00, output=10.00, cache_write=2.50, cache_read=0.20),
    # Models the observer's server-side refusal fallback may route to.
    "claude-sonnet-5": ModelPrice(input=2.00, output=10.00, cache_write=2.50, cache_read=0.20),
    "claude-opus-5-5": ModelPrice(input=4.00, output=20.00, cache_write=5.00, cache_read=0.40),
    "claude-opus-4-8": ModelPrice(input=5.00, output=25.00, cache_write=6.25, cache_read=0.50),
}


def load_api_key() -> str:
    """Read the Claude API key from the key file (`{"claude-key": "..."}`)."""
    try:
        data = json.loads(KEY_FILE.read_text())
    except FileNotFoundError as exc:
        raise RuntimeError(f"API key file not found at {KEY_FILE}") from exc
    key = str(data.get("claude-key") or "").strip()
    if not key:
        raise RuntimeError(f'API key file {KEY_FILE} has no "claude-key" entry')
    return key
