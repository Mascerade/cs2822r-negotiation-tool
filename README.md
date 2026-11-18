# NegotiAItor

Prepare for a real negotiation in three guided steps:

1. **Explore.** Drop in your materials. AI simulations try many strategies against several guesses about the other side.
2. **Learn.** A short quiz on what matters.
3. **Strategize.** Test a move on a map of the players and see what changes.
4. **Go live.** Keep it open at the table: it transcribes, tracks who you are really facing, ticks off the lessons that come up, and writes the notes. Demo only for now; `docs/LIVE_SESSIONS.md` has the plan and the tech stack for the real thing (AssemblyAI streaming with speaker labels, Claude Haiku 5.5 labeling each line).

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

**Frontend-only demo:** `npm run mock` replays a real case in the browser with no backend and no cost. See `docs/MOCK_DEMO.md`.

**Backend demo mode:** start the backend with `NEGOTIAITOR_DEMO=1` for canned responses. It needs no API key, costs nothing, and runs every step end to end, so it's the way to try the UI.

Cases are saved as JSON in `backend/data/cases/` and simulations in `backend/data/runs/` (both git-ignored). Override the location with `NEGOTIAITOR_DATA_DIR`.

## Providers and models

The key lives in `api-key.json` at the repo root as `{"claude-key": "..."}`. The file is git-ignored. Point `NEGOTIAITOR_KEY_FILE` elsewhere to use a different file.
Without that file, the key is read from `ANTHROPIC_API_KEY`. When launching from inside Claude Code, unset `ANTHROPIC_BASE_URL` first; the SDK otherwise sends requests to Claude Code's proxy.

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

The app shows an estimate before you explore (adjustable under "Adjust") and a running total in the top bar. With the default settings (8 simulations, up to 6 rounds), exploring a 28-document packet costs about $0.55 on the Anthropic API (simulations run on Haiku 5.5 at about 2 cents each; Sonnet does the rest). A strategy test costs about $0.25. See `docs/MODEL_STUDY.md` for how the models were chosen. Prices are in `backend/app/config.py`; the estimate is in `backend/app/experiments.py`.

## Tests

```bash
cd backend && .venv/bin/python -m pytest      # scripted fake LLM, no API calls
cd frontend && npm run build && npm run lint
```
