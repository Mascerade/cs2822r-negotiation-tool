# NegotiAItor

Prepare for a real negotiation in three steps:

1. **Explore.** Drop in everything you have. The app works out who the two sides are and what's true, then runs a batch of AI-vs-AI simulations that try different strategies against different guesses about the other side.
2. **Learn.** A short true/false and multiple-choice quiz makes sure you know the facts, rumors and insights that matter. Wrong answers teach.
3. **Strategize.** A map of the players shows who leans which way. Type a strategy, and the app predicts how the map changes, what objections you'll hear, and where a deal would land.

`docs/V2_GUIDE.md` explains how all of it works. `VISION.md` is the product definition.

## Running it

```bash
# Backend (FastAPI). Python 3.12; the cs2822r conda env or any venv works.
cd backend
python -m venv .venv && .venv/bin/pip install -r requirements.txt   # first time only
.venv/bin/uvicorn app.main:app --reload --port 8000 --timeout-graceful-shutdown 2

# Frontend (Vite + React + TypeScript + SASS modules), in another terminal
cd frontend
npm install        # first time only
npm run dev        # http://localhost:5173 (proxies /api to :8000)
```

`--timeout-graceful-shutdown` matters with `--reload`: the case event stream stays open, and without a timeout uvicorn waits for it forever before reloading.

**Demo mode:** start the backend with `NEGOTIAITOR_DEMO=1` for canned responses. It needs no API key, costs nothing, and runs every step end to end, so it's the way to try the UI.

Cases are saved as JSON in `backend/data/cases/` and simulations in `backend/data/runs/` (both git-ignored). Override the location with `NEGOTIAITOR_DATA_DIR`.

## Providers and models

The key lives in `api-key.json` at the repo root as `{"claude-key": "..."}`. The file is git-ignored. Point `NEGOTIAITOR_KEY_FILE` elsewhere to use a different file.

| `NEGOTIAITOR_PROVIDER` | Key | Simulations | Analysis, synthesis, quiz, map |
|---|---|---|---|
| `harvard` (default) | Harvard API Portal key for HUIT AI Services (Bedrock), sent as `x-api-key` | `us.anthropic.claude-haiku-4-5-20251001-v1:0` | `us.anthropic.claude-sonnet-4-6` |
| `anthropic` | Anthropic Console key (`sk-ant-...`) | `claude-haiku-4-5` | `claude-sonnet-5-5` |

Override the models with `NEGOTIAITOR_NEGOTIATOR_MODEL` / `NEGOTIAITOR_OBSERVER_MODEL`. The Harvard gateway has three limits:

- It refuses Sonnet 5.5 (403).
- Its Sonnet 5 rejects structured outputs, which every case-level call relies on. That's why Sonnet 4.6 is the default there.
- It doesn't support top-level automatic caching or server-side fallbacks.

`NEGOTIAITOR_SIM_CONCURRENCY` (default 4) caps how many simulations run at once.

Check your remaining monthly budget with `curl -H "x-api-key: $KEY" https://apis.huit.harvard.edu/ais-bedrock-llm/apigee/quota`.

## Cost

The app shows an estimate before you explore (adjustable under "Adjust") and a running total in the top bar. With the default settings (8 simulations, up to 6 rounds), exploring costs roughly $1 to $1.50 for a typical case packet. Each new strategy test runs up to 6 more simulations. Prices are in `backend/app/config.py`; the estimate is in `backend/app/experiments.py`.

## Tests

```bash
cd backend && .venv/bin/python -m pytest      # scripted fake LLM, no API calls
cd frontend && npm run build && npm run lint
```
